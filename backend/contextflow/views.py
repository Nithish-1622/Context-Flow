import time
import io
import json
import uuid
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.views.decorators.csrf import ensure_csrf_cookie
from django.http import JsonResponse
from django.http import StreamingHttpResponse
from django.db.models import Q
from django.conf import settings
from django.utils import timezone
from django.utils.html import escape
from django.utils.text import slugify
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from .harness import ChatHarness, HarnessConfig
from .embeddings import EmbeddingError, embed_text, retrieve_memories
from .document_rendering import add_markdown_to_docx, build_pdf, markdown_to_html
from .models import ContextSnapshot, Conversation, DocumentVersion, KnowledgeEntity, KnowledgeRelationship, MemoryAuditLog, MemoryRecord, Message, Project, StudyDocument
from .providers import ProviderError, get_provider
from .serializers import ConversationSerializer, KnowledgeEntitySerializer, KnowledgeRelationshipSerializer, MemorySerializer, ProjectSerializer, StudyDocumentSerializer

class OwnedModelViewSet(viewsets.ModelViewSet):
    def perform_create(self, serializer):
        user = self.request.user if self.request.user.is_authenticated else None
        serializer.save(owner=user)

    def owner_scope(self):
        if self.request.user.is_authenticated:
            return (Q(owner=self.request.user) | Q(owner__isnull=True)) if settings.DEBUG else Q(owner=self.request.user)
        return Q(owner__isnull=True) if settings.DEBUG else Q(pk__in=[])

def owner_scope_for(request):
    if request.user.is_authenticated:
        return (Q(owner=request.user) | Q(owner__isnull=True)) if settings.DEBUG else Q(owner=request.user)
    return Q(owner__isnull=True) if settings.DEBUG else Q(pk__in=[])

def retrieve_for_request(request, query, limit=8):
    queryset = MemoryRecord.objects.filter(owner_scope_for(request), status="active")
    memories, method = retrieve_memories(query, queryset, limit=limit)
    if memories:
        return memories, method
    terms = [term for term in query.split() if len(term) > 2][:8]
    keyword_filter = Q()
    for term in terms:
        keyword_filter |= Q(title__icontains=term) | Q(content__icontains=term)
    if terms:
        return list(queryset.filter(keyword_filter).order_by("-importance", "-confidence", "-updated_at")[:limit]), "keyword-fallback"
    return [], "no-candidates"

class ConversationViewSet(OwnedModelViewSet):
    serializer_class = ConversationSerializer
    def get_queryset(self):
        query = self.request.query_params.get("q", "")
        archived = self.request.query_params.get("archived", "false").lower() == "true"
        queryset = Conversation.objects.filter(self.owner_scope())
        if self.action not in {"restore", "destroy"}:
            queryset = queryset.filter(archived_at__isnull=not archived)
        if query:
            queryset = queryset.filter(Q(title__icontains=query) | Q(messages__content__icontains=query)).distinct()
        return queryset.prefetch_related("messages").order_by("-updated_at")

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):
        conversation = self.get_object()
        conversation.archived_at = timezone.now()
        conversation.save(update_fields=["archived_at", "updated_at"])
        return Response({"id": str(conversation.id), "archived_at": conversation.archived_at})

    @action(detail=True, methods=["post"])
    def restore(self, request, pk=None):
        conversation = self.get_object()
        conversation.archived_at = None
        conversation.save(update_fields=["archived_at", "updated_at"])
        return Response({"id": str(conversation.id), "archived_at": None})

class ProjectViewSet(OwnedModelViewSet):
    serializer_class = ProjectSerializer
    def get_queryset(self):
        return Project.objects.filter(self.owner_scope()).order_by("-updated_at")

class MemoryViewSet(OwnedModelViewSet):
    serializer_class = MemorySerializer
    def get_queryset(self):
        query = self.request.query_params.get("q", "")
        return MemoryRecord.objects.filter(self.owner_scope(), status="active").filter(Q(title__icontains=query) | Q(content__icontains=query)).order_by("-importance", "-updated_at")

    def perform_create(self, serializer):
        memory = serializer.save(owner=self.request.user if self.request.user.is_authenticated else None)
        memory.embedding = embed_text(f"{memory.title}\n{memory.content}").vector
        memory.save(update_fields=["embedding", "updated_at"])
        MemoryAuditLog.objects.create(memory=memory, action="created", details={"source": "memory_explorer"})

    def perform_update(self, serializer):
        previous = self.get_object()
        changed = previous.title != serializer.validated_data.get("title", previous.title) or previous.content != serializer.validated_data.get("content", previous.content)
        memory = serializer.save()
        if changed:
            memory.embedding = embed_text(f"{memory.title}\n{memory.content}").vector
            memory.save(update_fields=["embedding", "updated_at"])
            MemoryAuditLog.objects.create(memory=memory, action="updated", details={"source": "memory_explorer"})

class StudyDocumentViewSet(OwnedModelViewSet):
    serializer_class = StudyDocumentSerializer
    def get_queryset(self):
        return StudyDocument.objects.filter(self.owner_scope()).order_by("-updated_at")

@api_view(["POST"])
def assemble_context(request):
    query = str(request.data.get("query", "")).strip()
    if not query:
        return Response({"detail": "query is required"}, status=status.HTTP_400_BAD_REQUEST)
    try:
        candidates, retrieval_provider = retrieve_for_request(request, query, limit=10)
    except EmbeddingError as exc:
        return Response({"detail": str(exc)}, status=503)
    memories = MemorySerializer(candidates, many=True).data
    return Response({"query": query, "memories": memories, "tokens_used": sum(len(item["content"].split()) for item in memories), "strategy": retrieval_provider})

@api_view(["GET"])
def context_usage(request):
    conversations = Conversation.objects.filter(owner_scope_for(request))
    conversation_id = request.query_params.get("conversation_id")
    if conversation_id:
        conversations = conversations.filter(id=conversation_id)
    snapshots = ContextSnapshot.objects.filter(conversation__in=conversations).order_by("-created_at")
    latest = snapshots.first()
    if latest is None:
        return Response({"tokens_used": 0, "token_budget": settings.CONTEXTFLOW_CONTEXT_BUDGET, "retrieval_latency_ms": 0, "memory_count": 0})
    return Response({
        "tokens_used": latest.tokens_used,
        "token_budget": latest.token_budget,
        "retrieval_latency_ms": latest.retrieval_latency_ms,
        "memory_count": len(latest.selected_memories),
        "selected_memories": latest.selected_memories,
        "created_at": latest.created_at,
    })

@api_view(["POST"])
def chat_respond(request):
    query = str(request.data.get("query", "")).strip()
    harness = ChatHarness(HarnessConfig(context_budget=settings.CONTEXTFLOW_CONTEXT_BUDGET))
    try:
        harness.validate_user_input(query)
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    owner_scope = owner_scope_for(request)
    start = time.perf_counter()
    try:
        candidates, retrieval_method = retrieve_for_request(request, query)
    except EmbeddingError as exc:
        return Response({"detail": str(exc)}, status=503)
    memories = MemorySerializer(candidates, many=True).data
    history = request.data.get("history", [])
    if not isinstance(history, list):
        return Response({"detail": "history must be a list"}, status=status.HTTP_400_BAD_REQUEST)
    messages = harness.assemble_messages(history, query, memories)

    try:
        provider_name = str(request.data.get("provider", "groq"))
        provider = get_provider(provider_name, request.data.get("model"))
        result = provider.generate(messages)
    except ProviderError as exc:
        return Response({"detail": str(exc), "code": "provider_unavailable"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

    conversation = None
    conversation_id = request.data.get("conversation_id")
    if conversation_id:
        conversation = Conversation.objects.filter(owner_scope, id=conversation_id).first()
        if conversation is None:
            return Response({"detail": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)
    parent_message = None
    parent_message_id = request.data.get("parent_message_id")
    if parent_message_id:
        if conversation is None:
            return Response({"detail": "A conversation is required to branch a message."}, status=status.HTTP_400_BAD_REQUEST)
        parent_message = Message.objects.filter(id=parent_message_id, conversation=conversation).first()
        if parent_message is None:
            return Response({"detail": "Parent message not found in this conversation."}, status=status.HTTP_400_BAD_REQUEST)
    if conversation is None:
        conversation = Conversation.objects.create(
            title=query[:200],
            owner=request.user if request.user.is_authenticated else None,
        )
    elif conversation.title == "New conversation":
        conversation.title = query[:200]
        conversation.save(update_fields=["title", "updated_at"])
    user_message = Message.objects.create(
        conversation=conversation, role="user", content=query, token_count=len(query.split()),
        parent=parent_message,
    )
    assistant_message = Message.objects.create(
        conversation=conversation,
        role="assistant",
        content=result.content,
        token_count=result.completion_tokens,
        parent=user_message,
    )
    if not settings.TESTING:
        from .tasks import extract_memory_from_message
        extract_memory_from_message.delay(str(user_message.id))
    latency = (time.perf_counter() - start) * 1000
    ContextSnapshot.objects.create(
        conversation=conversation,
        query=query,
        selected_memories=memories,
        token_budget=settings.CONTEXTFLOW_CONTEXT_BUDGET,
        tokens_used=result.prompt_tokens + result.completion_tokens,
        retrieval_latency_ms=latency,
    )
    return Response({
        "message": {"id": str(assistant_message.id), "role": "assistant", "content": result.content},
        "conversation_id": str(conversation.id),
        "provider": result.provider,
        "model": result.model,
        "memories": memories,
        "harness": {
            "context_budget": settings.CONTEXTFLOW_CONTEXT_BUDGET,
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
            "retrieval_latency_ms": round(latency, 2),
            "prompt_injection_detected": harness.contains_prompt_injection(query),
        },
    })

@api_view(["POST"])
def chat_stream(request):
    query = str(request.data.get("query", "")).strip()
    harness = ChatHarness(HarnessConfig(context_budget=settings.CONTEXTFLOW_CONTEXT_BUDGET))
    try:
        harness.validate_user_input(query)
        history = request.data.get("history", [])
        if not isinstance(history, list):
            raise ValueError("history must be a list")
        candidates, _ = retrieve_for_request(request, query)
        memories = MemorySerializer(candidates, many=True).data
        messages = harness.assemble_messages(history, query, memories)
        provider = get_provider(str(request.data.get("provider", "groq")), request.data.get("model"))
    except (ValueError, ProviderError) as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except EmbeddingError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    conversation = None
    conversation_id = request.data.get("conversation_id")
    if conversation_id:
        conversation = Conversation.objects.filter(owner_scope_for(request), id=conversation_id).first()
        if conversation is None:
            return Response({"detail": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)
    parent_message = None
    parent_message_id = request.data.get("parent_message_id")
    if parent_message_id:
        if conversation is None:
            return Response({"detail": "A conversation is required to branch a message."}, status=status.HTTP_400_BAD_REQUEST)
        parent_message = Message.objects.filter(id=parent_message_id, conversation=conversation).first()
        if parent_message is None:
            return Response({"detail": "Parent message not found in this conversation."}, status=status.HTTP_400_BAD_REQUEST)

    def events():
        nonlocal conversation
        collected = []
        started = time.perf_counter()
        try:
            if not hasattr(provider, "stream"):
                raise ProviderError(f"{provider.name} does not expose streaming for this adapter.")
            for token in provider.stream(messages):
                collected.append(token)
                yield f"data: {json.dumps({'token': token})}\n\n"
            if conversation is None:
                conversation = Conversation.objects.create(
                    title=query[:200],
                    owner=request.user if request.user.is_authenticated else None,
                )
            elif conversation.title == "New conversation":
                conversation.title = query[:200]
            user_message = Message.objects.create(
                conversation=conversation, role="user", content=query, token_count=len(query.split()),
                parent=parent_message,
            )
            assistant_content = "".join(collected)
            assistant_message = Message.objects.create(
                conversation=conversation, role="assistant", content=assistant_content,
                token_count=len(assistant_content.split()), parent=user_message,
            )
            conversation.save(update_fields=["title", "updated_at"])
            ContextSnapshot.objects.create(
                conversation=conversation, query=query, selected_memories=memories,
                token_budget=settings.CONTEXTFLOW_CONTEXT_BUDGET,
                tokens_used=len(" ".join(item["content"] for item in messages).split()) + len(assistant_content.split()),
                retrieval_latency_ms=(time.perf_counter() - started) * 1000,
            )
            if not settings.TESTING:
                from .tasks import extract_memory_from_message
                extract_memory_from_message.delay(str(user_message.id))
            yield f"data: {json.dumps({'meta': {'conversation_id': str(conversation.id), 'message_id': str(assistant_message.id), 'user_message_id': str(user_message.id), 'provider': provider.name, 'model': provider.model, 'sources': len(memories)}})}\n\n"
            yield "data: [DONE]\n\n"
        except ProviderError as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    response = StreamingHttpResponse(events(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response

@api_view(["POST"])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def register(request):
    username = str(request.data.get("username", "")).strip()
    password = str(request.data.get("password", ""))
    if len(username) < 3 or len(password) < 8:
        return Response({"detail": "Username must have 3 characters and password 8 characters."}, status=400)
    if User.objects.filter(username=username).exists():
        return Response({"detail": "Username already exists."}, status=409)
    user = User.objects.create_user(username=username, password=password)
    login(request, user)
    return Response({"id": user.id, "username": user.username}, status=201)

@api_view(["POST"])
@permission_classes([AllowAny])
def login_view(request):
    user = authenticate(username=request.data.get("username"), password=request.data.get("password"))
    if not user:
        return Response({"detail": "Invalid credentials."}, status=401)
    login(request, user)
    return Response({"id": user.id, "username": user.username})

@api_view(["POST"])
def logout_view(request):
    logout(request)
    return Response(status=204)

@api_view(["GET"])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def profile(request):
    if not request.user.is_authenticated:
        return Response({"detail": "Authentication required."}, status=401)
    return Response({"id": request.user.id, "username": request.user.username})

@ensure_csrf_cookie
def csrf_token(request):
    return JsonResponse({"detail": "CSRF cookie set"})

@api_view(["DELETE"])
@permission_classes([AllowAny])
def delete_account(request):
    if not request.user.is_authenticated:
        return Response({"detail": "Authentication required."}, status=401)
    user = request.user
    logout(request)
    user.delete()
    return Response(status=204)

@api_view(["POST"])
def export_document(request, document_id):
    if request.method != "POST":
        from django.http import HttpResponseNotAllowed
        return HttpResponseNotAllowed(["POST"])
    try:
        document = StudyDocument.objects.get(owner_scope_for(request), pk=uuid.UUID(str(document_id)))
    except (StudyDocument.DoesNotExist, ValueError):
        document = None
    if not document:
        return Response({"detail": "Document not found."}, status=status.HTTP_404_NOT_FOUND)
    content = document.content if isinstance(document.content, dict) else {}
    lines = [f"# {document.title}", "", f"Subject: {document.subject}", ""]
    for section in content.get("sections", []):
        lines.extend([f"## {section.get('title', 'Section')}", "", section.get("content", ""), ""])
    export_format = request.query_params.get("export_format", "md").lower()
    filename = slugify(document.title) or "study-document"
    if export_format == "md":
        from django.http import HttpResponse
        metadata = f"---\ntitle: {json.dumps(document.title)}\nsubject: {json.dumps(document.subject)}\n---\n\n"
        response = HttpResponse(metadata + "\n".join(lines), content_type="text/markdown; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{filename}.md"'
        return response
    if export_format == "html":
        sections = []
        for section in content.get("sections", []):
            title = escape(section.get("title", "Section"))
            rendered = markdown_to_html(section.get("content", ""))
            sections.append(f"<section><h2>{title}</h2>{rendered}</section>")
        html = (
            "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            f"<title>{escape(document.title)}</title>"
            f"<meta name=\"description\" content=\"{escape(document.subject)}\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            "<style>body{font:16px/1.6 system-ui,sans-serif;max-width:800px;margin:40px auto;padding:0 20px}"
            "h1,h2{line-height:1.2}section{margin:2em 0}pre{overflow:auto;background:#f1f5f9;padding:1em}"
            "table{border-collapse:collapse;width:100%}th,td{border:1px solid #cbd5e1;padding:.5em}</style>"
            f"</head><body><h1>{escape(document.title)}</h1>"
            f"<p><strong>Subject:</strong> {escape(document.subject)}</p>"
            f"{''.join(sections)}</body></html>"
        )
        from django.http import HttpResponse
        response = HttpResponse(html, content_type="text/html; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{filename}.html"'
        return response
    if export_format == "docx":
        from docx import Document
        doc = Document()
        doc.core_properties.title = document.title
        doc.core_properties.subject = document.subject
        doc.add_heading(document.title, 0)
        doc.add_paragraph(f"Subject: {document.subject}")
        for section in content.get("sections", []):
            doc.add_heading(section.get("title", "Section"), level=1)
            add_markdown_to_docx(doc, section.get("content", ""))
        output = io.BytesIO()
        doc.save(output)
        response = StreamingHttpResponse(iter([output.getvalue()]), content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        response["Content-Disposition"] = f'attachment; filename="{filename}.docx"'
        return response
    if export_format == "pdf":
        output = io.BytesIO()
        build_pdf(document.title, document.subject, content.get("sections", []), output)
        response = StreamingHttpResponse(iter([output.getvalue()]), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}.pdf"'
        return response
    return Response({"detail": "export_format must be md, html, docx, or pdf"}, status=400)

@api_view(["POST"])
def regenerate_section(request, document_id, section_id):
    document = StudyDocument.objects.filter(owner_scope_for(request), id=document_id).first()
    if not document:
        return Response({"detail": "Document not found."}, status=404)
    sections = document.content.get("sections", []) if isinstance(document.content, dict) else []
    try:
        index = int(section_id)
        section = sections[index]
    except (ValueError, IndexError, TypeError):
        return Response({"detail": "Section not found."}, status=404)
    instruction = str(request.data.get("instruction", "")).strip()
    if not instruction:
        return Response({"detail": "instruction is required"}, status=400)
    old_content = section.get("content", "")
    try:
        provider = get_provider(str(request.data.get("provider", "groq")), request.data.get("model"))
        generated = provider.generate([
            {
                "role": "system",
                "content": (
                    "You are ContextFlow Study Mode. Rewrite only the selected study section according to the user's "
                    "instruction. Return only the replacement section content. Preserve factual accuracy and do not "
                    "claim to have accessed sources not provided."
                ),
            },
            {
                "role": "user",
                "content": f"Section title: {section.get('title', '')}\nCurrent content:\n{old_content}\n\nEdit request:\n{instruction}",
            },
        ])
    except ProviderError as exc:
        return Response({"detail": str(exc), "code": "provider_unavailable"}, status=503)
    version_number = document.versions.count() + 1
    DocumentVersion.objects.create(document=document, version=version_number, content=document.content)
    section["content"] = generated.content
    document.content = {"sections": sections}
    document.save(update_fields=["content", "updated_at"])
    return Response({"document": StudyDocumentSerializer(document).data, "version": version_number, "provider": generated.provider, "model": generated.model})

@api_view(["POST"])
def generate_study_document(request):
    subject = str(request.data.get("subject", "")).strip()
    objective = str(request.data.get("objective", "Build a structured study guide")).strip()
    if not subject:
        return Response({"detail": "subject is required"}, status=400)
    prompt = (
        "Create a concise, accurate study guide as valid JSON only, shape "
        '{"title":"...","sections":[{"title":"...","content":"..."}]}. '
        f"Subject: {subject}\nLearning objective: {objective}\n"
        "Include an introduction, core concepts, practical example, common pitfalls, and revision notes. "
        "Do not include markdown fences."
    )
    try:
        provider = get_provider(str(request.data.get("provider", "groq")), request.data.get("model"))
        generated = provider.generate([{"role": "user", "content": prompt}])
        payload = json.loads(generated.content)
        if not isinstance(payload.get("sections"), list) or not payload["sections"]:
            raise ValueError("The provider returned no study sections.")
    except (ProviderError, json.JSONDecodeError, ValueError) as exc:
        return Response({"detail": f"Study generation failed: {exc}"}, status=503)
    document = StudyDocument.objects.create(
        owner=request.user if request.user.is_authenticated else None,
        title=str(payload.get("title") or subject)[:200],
        subject=subject[:200],
        content={"sections": [
            {"title": str(section.get("title", "Section"))[:200], "content": str(section.get("content", ""))}
            for section in payload["sections"] if isinstance(section, dict)
        ]},
    )
    return Response(StudyDocumentSerializer(document).data, status=201)

@api_view(["GET"])
def document_versions(request, document_id):
    document = StudyDocument.objects.filter(owner_scope_for(request), id=document_id).first()
    if not document:
        return Response({"detail": "Document not found."}, status=404)
    return Response({
        "document_id": str(document.id),
        "versions": [
            {"id": str(version.id), "version": version.version, "content": version.content, "created_at": version.created_at}
            for version in document.versions.order_by("-version")
        ],
    })

@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    return Response({"status": "ok", "service": "contextflow-api", "guest_mode": settings.DEBUG})

@api_view(["GET"])
def knowledge_graph(request):
    owner_scope = owner_scope_for(request)
    entities = KnowledgeEntity.objects.filter(owner_scope)[:500]
    relationships = KnowledgeRelationship.objects.filter(source__in=entities, target__in=entities).select_related("source", "target")[:1000]
    return Response({
        "entities": KnowledgeEntitySerializer(entities, many=True).data,
        "relationships": KnowledgeRelationshipSerializer(relationships, many=True).data,
    })

@api_view(["GET"])
def knowledge_graph_traverse(request, entity_id):
    try:
        depth = min(max(int(request.query_params.get("depth", 2)), 1), 4)
        start = KnowledgeEntity.objects.get(owner_scope_for(request), id=entity_id)
    except (ValueError, KnowledgeEntity.DoesNotExist):
        return Response({"detail": "Entity not found."}, status=404)
    visited = {start.id}
    frontier = {start.id}
    edges = []
    for _ in range(depth):
        relations = KnowledgeRelationship.objects.filter(source_id__in=frontier).filter(
            Q(target__in=KnowledgeEntity.objects.filter(owner_scope_for(request)))
        ).select_related("target")
        frontier = set()
        for relation in relations:
            edges.append(relation)
            if relation.target_id not in visited:
                visited.add(relation.target_id)
                frontier.add(relation.target_id)
        if not frontier:
            break
    nodes = KnowledgeEntity.objects.filter(owner_scope_for(request), id__in=visited)
    return Response({
        "depth": depth,
        "entities": KnowledgeEntitySerializer(nodes, many=True).data,
        "relationships": KnowledgeRelationshipSerializer(edges, many=True).data,
    })

@api_view(["GET"])
def analytics_usage(request):
    owner_scope = owner_scope_for(request)
    conversations = Conversation.objects.filter(owner_scope).count()
    messages = Message.objects.filter(conversation__in=Conversation.objects.filter(owner_scope)).count()
    memories = MemoryRecord.objects.filter(owner_scope).count()
    snapshots = ContextSnapshot.objects.filter(conversation__in=Conversation.objects.filter(owner_scope))
    return Response({
        "conversations": conversations,
        "messages": messages,
        "memories": memories,
        "context_snapshots": snapshots.count(),
        "tokens_used": sum(snapshot.tokens_used for snapshot in snapshots),
        "average_retrieval_latency_ms": round(sum(snapshot.retrieval_latency_ms for snapshot in snapshots) / snapshots.count(), 2) if snapshots.exists() else 0,
    })
