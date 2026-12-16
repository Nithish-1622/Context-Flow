from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from unittest.mock import patch
from .models import MemoryRecord, StudyDocument
from .graph import extract_graph_from_message
from .embeddings import EmbeddingError, embed_text, retrieve_memories
from .harness import ChatHarness
from .providers import GroqProvider, ProviderError, ProviderResponse, get_provider
from .memory_extraction import extract_facts

@override_settings(DEBUG=True)
class ContextFlowApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        from django.contrib.auth.models import User
        self.user = User.objects.create_user(username="test-owner", password="secure-pass")
        MemoryRecord.objects.create(owner=self.user, title="PostgreSQL decision", content="RevPilot uses PostgreSQL.", importance=0.9, confidence=0.95)

    def test_health_endpoint(self):
        response = self.client.get("/api/v1/health/")
        self.assertEqual(response.status_code, 200, response.content.decode())
        self.assertEqual(response.data["status"], "ok")

    @override_settings(DEBUG=False)
    def test_anonymous_users_cannot_access_workspace_data_in_production_mode(self):
        response = self.client.get("/api/v1/conversations/")
        self.assertEqual(response.status_code, 403)

    def test_context_assembly_returns_ranked_memory(self):
        self.client.force_authenticate(self.user)
        response = self.client.post("/api/v1/context/assemble/", {"query": "PostgreSQL"}, format="json")
        self.assertEqual(response.status_code, 200, response.content.decode())
        self.assertEqual(len(response.data["memories"]), 1)
        self.assertEqual(response.data["memories"][0]["title"], "PostgreSQL decision")

    def test_context_assembly_requires_query(self):
        self.client.force_authenticate(self.user)
        response = self.client.post("/api/v1/context/assemble/", {}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_conversation_search_and_archive_are_persisted(self):
        from .models import Conversation, Message
        self.client.force_authenticate(self.user)
        conversation = Conversation.objects.create(owner=self.user, title="Architecture discussion")
        Message.objects.create(conversation=conversation, role="user", content="We chose PostgreSQL")
        search = self.client.get("/api/v1/conversations/?q=PostgreSQL")
        self.assertEqual([item["id"] for item in search.data["results"]], [str(conversation.id)])
        archive = self.client.post(f"/api/v1/conversations/{conversation.id}/archive/")
        self.assertEqual(archive.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/conversations/").data["results"], [])
        archived = self.client.get("/api/v1/conversations/?archived=true")
        self.assertEqual([item["id"] for item in archived.data["results"]], [str(conversation.id)])
        restore = self.client.post(f"/api/v1/conversations/{conversation.id}/restore/")
        self.assertEqual(restore.status_code, 200)
        self.assertEqual([item["id"] for item in self.client.get("/api/v1/conversations/").data["results"]], [str(conversation.id)])

    def test_conversation_cannot_be_assigned_to_another_users_project(self):
        from django.contrib.auth.models import User
        from .models import Conversation, Project
        self.client.force_authenticate(self.user)
        other = User.objects.create_user(username="other-project-owner", password="secure-pass")
        project = Project.objects.create(owner=other, name="Private project")
        conversation = Conversation.objects.create(owner=self.user, title="My conversation")
        response = self.client.patch(
            f"/api/v1/conversations/{conversation.id}/",
            {"project": str(project.id)},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        conversation.refresh_from_db()
        self.assertIsNone(conversation.project_id)

    def test_study_document_and_memory_cannot_be_assigned_to_another_users_project(self):
        from django.contrib.auth.models import User
        from .models import Project
        self.client.force_authenticate(self.user)
        other = User.objects.create_user(username="other-document-owner", password="secure-pass")
        project = Project.objects.create(owner=other, name="Private project")
        document = StudyDocument.objects.create(owner=self.user, title="Private notes", subject="Testing", content={})
        document_response = self.client.patch(
            f"/api/v1/study/documents/{document.id}/",
            {"project": str(project.id)},
            format="json",
        )
        self.assertEqual(document_response.status_code, 400)
        document.refresh_from_db()
        self.assertIsNone(document.project_id)

        memory = MemoryRecord.objects.get(owner=self.user)
        memory_response = self.client.patch(
            f"/api/v1/memory/{memory.id}/",
            {"project": str(project.id)},
            format="json",
        )
        self.assertEqual(memory_response.status_code, 400)
        memory.refresh_from_db()
        self.assertIsNone(memory.project_id)

    def test_study_document_assignment_updates_project_metadata(self):
        from .models import Project
        self.client.force_authenticate(self.user)
        project = Project.objects.create(owner=self.user, name="Study project")
        document = StudyDocument.objects.create(owner=self.user, title="Study notes", subject="Testing", content={})
        response = self.client.patch(
            f"/api/v1/study/documents/{document.id}/",
            {"project": str(project.id)},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content.decode())
        self.assertEqual(response.data["project_name"], "Study project")
        memory = MemoryRecord.objects.get(owner=self.user)
        memory_response = self.client.patch(
            f"/api/v1/memory/{memory.id}/",
            {"project": str(project.id)},
            format="json",
        )
        self.assertEqual(memory_response.status_code, 200, memory_response.content.decode())
        projects = self.client.get("/api/v1/projects/").data["results"]
        self.assertEqual(projects[0]["document_count"], 1)
        self.assertEqual(projects[0]["memory_count"], 1)

    def test_project_workspace_saves_structured_architecture_and_planning_details(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/api/v1/projects/",
            {
                "name": "ContextFlow",
                "description": "Memory-aware AI workspace",
                "architecture": "React frontend with a Django API.",
                "technology_stack": ["React", "Django"],
                "decisions": ["Use PostgreSQL for production."],
                "tasks": ["Add project-specific retrieval."],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content.decode())
        self.assertEqual(response.data["technology_stack"], ["React", "Django"])
        self.assertEqual(response.data["decisions"], ["Use PostgreSQL for production."])
        response = self.client.patch(
            f"/api/v1/projects/{response.data['id']}/",
            {"tasks": "this must be a list"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_harness_removes_old_history_to_fit_budget(self):
        harness = ChatHarness()
        messages = harness.assemble_messages(
            [{"role": "user", "content": "old " * 1000}, {"role": "assistant", "content": "reply " * 1000}],
            "new question",
            [],
        )
        self.assertLessEqual(len(" ".join(item["content"] for item in messages).split()), 30000)

    @patch("contextflow.views.get_provider")
    def test_chat_response_uses_provider_and_persists_messages(self, provider_factory):
        self.client.force_authenticate(self.user)
        provider_factory.return_value.generate.return_value = ProviderResponse(
            content="Grounded answer", provider="groq", model="test-model", prompt_tokens=12, completion_tokens=3
        )
        response = self.client.post("/api/v1/chat/respond/", {"query": "PostgreSQL", "provider": "groq"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["message"]["content"], "Grounded answer")
        self.assertEqual(response.data["harness"]["prompt_injection_detected"], False)

    @patch("contextflow.views.get_provider")
    def test_streaming_chat_persists_turn_and_returns_conversation_metadata(self, provider_factory):
        self.client.force_authenticate(self.user)
        provider = provider_factory.return_value
        provider.name = "groq"
        provider.model = "mock"
        provider.stream.return_value = iter(["A grounded", " answer"])
        response = self.client.post(
            "/api/v1/chat/stream/",
            {"query": "What does this project use?", "history": [{"role": "user", "content": "What does this project use?"}]},
            format="json",
        )
        body = b"".join(response.streaming_content).decode()
        self.assertIn('"token": "A grounded"', body)
        self.assertIn('"conversation_id"', body)
        from .models import Conversation, Message, ContextSnapshot
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(Message.objects.count(), 2)
        self.assertEqual(ContextSnapshot.objects.count(), 1)
        user_message = Message.objects.get(role="user")
        self.assertEqual(Message.objects.get(role="assistant").parent, user_message)

    @patch("contextflow.views.get_provider")
    def test_streaming_chat_creates_a_message_branch(self, provider_factory):
        from .models import Conversation, Message
        self.client.force_authenticate(self.user)
        conversation = Conversation.objects.create(owner=self.user, title="Branching")
        original = Message.objects.create(conversation=conversation, role="user", content="Original question")
        provider = provider_factory.return_value
        provider.name = "groq"
        provider.model = "mock"
        provider.stream.return_value = iter(["Alternative answer"])
        response = self.client.post(
            "/api/v1/chat/stream/",
            {
                "query": "Reworded question",
                "history": [{"role": "user", "content": "Reworded question"}],
                "conversation_id": str(conversation.id),
                "parent_message_id": str(original.id),
            },
            format="json",
        )
        b"".join(response.streaming_content)
        branch_user = Message.objects.get(conversation=conversation, content="Reworded question")
        branch_assistant = Message.objects.get(conversation=conversation, role="assistant")
        self.assertEqual(branch_user.parent, original)
        self.assertEqual(branch_assistant.parent, branch_user)

    def test_markdown_export_returns_saved_document(self):
        self.client.force_authenticate(self.user)
        document = StudyDocument.objects.create(owner=self.user, title="Operating Systems", subject="OS", content={"sections": [{"title": "Paging", "content": "Pages map virtual memory."}]})
        response = self.client.post(f"/api/v1/documents/{document.id}/export/")
        self.assertEqual(response.status_code, 200)
        self.assertIn('title: "Operating Systems"', response.content.decode())
        self.assertIn("## Paging", response.content.decode())

    def test_html_export_preserves_structure_and_escapes_content(self):
        self.client.force_authenticate(self.user)
        document = StudyDocument.objects.create(
            owner=self.user,
            title="HTML export",
            subject="Security",
            content={"sections": [{
                "title": "Example",
                "content": (
                    "<script>alert(1)</script>\n\n**Bold text**\n\n"
                    "```python\nprint('<safe>')\n```\n\n"
                    "| Name | Value |\n| --- | --- |\n| A | B |\n\n$E=mc^2$"
                ),
            }]},
        )
        response = self.client.post(f"/api/v1/documents/{document.id}/export/?export_format=html")
        html = response.content.decode()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/html; charset=utf-8")
        self.assertIn("<h2>Example</h2>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertIn("<strong>Bold text</strong>", html)
        self.assertIn('<code class="language-python">', html)
        self.assertIn("<table>", html)
        self.assertIn('class="math"', html)
        self.assertNotIn("<script>", html)

    def test_provider_selection_reports_missing_credentials(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(ProviderError):
                get_provider("gemini")

    def test_groq_provider_defaults_to_current_production_model(self):
        with patch.dict("os.environ", {}, clear=True), patch("contextflow.providers.OpenAI"):
            provider = GroqProvider(api_key="test-key")
        self.assertEqual(provider.model, "openai/gpt-oss-120b")

    def test_registration_login_and_profile(self):
        response = self.client.post("/api/v1/auth/register/", {"username": "nithish", "password": "secure-pass"}, format="json")
        self.assertEqual(response.status_code, 201)
        profile = self.client.get("/api/v1/auth/profile/")
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.data["username"], "nithish")

    def test_account_deletion_removes_authenticated_user(self):
        response = self.client.post("/api/v1/auth/register/", {"username": "delete-me", "password": "secure-pass"}, format="json")
        self.assertEqual(response.status_code, 201)
        response = self.client.delete("/api/v1/auth/delete/")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client.get("/api/v1/auth/profile/").status_code, 401)

    def test_pdf_and_docx_exports(self):
        self.client.force_authenticate(self.user)
        document = StudyDocument.objects.create(
            owner=self.user,
            title="Exports",
            subject="Testing",
            content={"sections": [{
                "title": "One",
                "content": (
                    "**Bold text**\n\n```python\nprint('hello')\n```\n\n"
                    "| Name | Value |\n| --- | --- |\n| A | B |\n\n$E=mc^2$"
                ),
            }]},
        )
        self.assertTrue(StudyDocument.objects.filter(id=document.id).exists())
        for export_format, content_type in (("pdf", "application/pdf"), ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")):
            response = self.client.post(f"/api/v1/documents/{document.id}/export/?export_format={export_format}")
            self.assertEqual(response.status_code, 200, export_format)
            self.assertTrue(response["Content-Type"].startswith(content_type))
            payload = b"".join(response.streaming_content)
            if export_format == "pdf":
                from io import BytesIO
                from pypdf import PdfReader
                reader = PdfReader(BytesIO(payload))
                extracted = reader.pages[0].extract_text()
                self.assertIn("Page 1", extracted)
                self.assertIn("hello", extracted)
                self.assertIn("Name", extracted)
                self.assertIn("E=mc^2", extracted)
                self.assertEqual(reader.metadata.title, "Exports")
                self.assertEqual(reader.metadata.subject, "Testing")
            else:
                from io import BytesIO
                from docx import Document
                exported = Document(BytesIO(payload))
                self.assertEqual(len(exported.tables), 1)
                self.assertTrue(any("print('hello')" in paragraph.text for paragraph in exported.paragraphs))
                self.assertTrue(any(run.bold for paragraph in exported.paragraphs for run in paragraph.runs))
                self.assertEqual(exported.core_properties.title, "Exports")
                self.assertEqual(exported.core_properties.subject, "Testing")

    def test_section_regeneration_creates_version(self):
        self.client.force_authenticate(self.user)
        document = StudyDocument.objects.create(owner=self.user, title="Study", subject="OS", content={"sections": [{"title": "Paging", "content": "Original"}]})
        with patch("contextflow.views.get_provider") as provider_factory:
            provider_factory.return_value.generate.return_value = ProviderResponse(
                content="Rewritten study content", provider="groq", model="mock", prompt_tokens=4, completion_tokens=5
            )
            response = self.client.post(
                f"/api/v1/study/documents/{document.id}/sections/0/regenerate/",
                {"instruction": "Simplify this for an exam answer"},
                format="json",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(document.versions.count(), 1)
        self.assertEqual(response.data["document"]["content"]["sections"][0]["content"], "Rewritten study content")

    @patch("contextflow.views.get_provider")
    def test_study_generation_persists_validated_sections(self, provider_factory):
        self.client.force_authenticate(self.user)
        provider_factory.return_value.generate.return_value = ProviderResponse(
            content='{"title":"Operating Systems","sections":[{"title":"Processes","content":"A process is executing code."}]}',
            provider="groq", model="mock", prompt_tokens=12, completion_tokens=14,
        )
        response = self.client.post("/api/v1/study/generate/", {"subject": "Operating Systems"}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["content"]["sections"][0]["title"], "Processes")

    def test_authenticated_users_do_not_see_other_users_documents(self):
        from django.contrib.auth.models import User
        owner = User.objects.create_user(username="owner", password="secure-pass")
        document = StudyDocument.objects.create(owner=owner, title="Private", subject="Private", content={})
        self.client.post("/api/v1/auth/register/", {"username": "other", "password": "secure-pass"}, format="json")
        response = self.client.get("/api/v1/study/documents/")
        ids = [row["id"] for row in response.data["results"]]
        self.assertNotIn(str(document.id), ids)

    def test_usage_analytics_is_data_backed(self):
        self.client.force_authenticate(self.user)
        response = self.client.get("/api/v1/analytics/usage/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("memories", response.data)

    def test_embedding_service_returns_normalized_development_vector(self):
        with patch.dict("os.environ", {"EMBEDDING_PROVIDER": "local"}):
            result = embed_text("PostgreSQL architecture decision")
        self.assertEqual(len(result.vector), 1536)
        self.assertEqual(result.provider, "local-hash-development")
        self.assertAlmostEqual(sum(value * value for value in result.vector), 1.0, places=5)

    def test_embedding_service_uses_configured_openai_compatible_endpoint(self):
        from types import SimpleNamespace
        vector = [0.25] * 1536
        with patch.dict("os.environ", {
            "EMBEDDING_PROVIDER": "openai-compatible",
            "EMBEDDING_API_KEY": "test-key",
            "EMBEDDING_BASE_URL": "https://embeddings.example/v1",
            "EMBEDDING_MODEL": "test-embedding-model",
        }):
            with patch("openai.OpenAI") as client_factory:
                client_factory.return_value.embeddings.create.return_value.data = [
                    SimpleNamespace(embedding=vector)
                ]
                result = embed_text("A semantic embedding test")
        self.assertEqual(result.vector, vector)
        self.assertEqual(result.provider, "openai-compatible:test-embedding-model")
        client_factory.assert_called_once()
        client_factory.return_value.embeddings.create.assert_called_once_with(
            model="test-embedding-model",
            input="A semantic embedding test",
            dimensions=1536,
        )

    @override_settings(DEBUG=False)
    def test_local_embeddings_are_disabled_outside_debug_mode(self):
        with patch.dict("os.environ", {"EMBEDDING_PROVIDER": "local"}):
            with self.assertRaisesRegex(EmbeddingError, "only in DEBUG mode"):
                embed_text("Must not use local fallback in production")

    @patch("contextflow.memory_extraction.get_provider")
    def test_structured_memory_extraction_requires_verbatim_evidence(self, provider_factory):
        provider_factory.return_value.name = "groq"
        provider_factory.return_value.generate.return_value = ProviderResponse(
            content='{"facts":[{"title":"Database choice","content":"Project uses PostgreSQL","evidence":"We use PostgreSQL","category":"semantic","importance":0.8,"confidence":0.9},{"title":"Invented","content":"Uses Oracle","evidence":"We use Oracle","category":"semantic","importance":0.8,"confidence":0.9}]}',
            provider="groq", model="test", prompt_tokens=4, completion_tokens=8,
        )
        facts, source = extract_facts("We use PostgreSQL.")
        self.assertEqual(source, "groq")
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["title"], "Database choice")

    @patch("contextflow.memory_extraction.get_provider")
    def test_memory_task_persists_fact_provenance(self, provider_factory):
        from .models import Conversation, MemorySource, Message, Project
        from .tasks import extract_memory_from_message
        provider_factory.return_value.name = "groq"
        provider_factory.return_value.generate.return_value = ProviderResponse(
            content='{"facts":[{"title":"Database choice","content":"RevPilot uses PostgreSQL","evidence":"We decided RevPilot uses PostgreSQL","category":"semantic","importance":0.8,"confidence":0.9}]}',
            provider="groq", model="test", prompt_tokens=4, completion_tokens=8,
        )
        project = Project.objects.create(name="RevPilot")
        conversation = Conversation.objects.create(title="Architecture", project=project)
        message = Message.objects.create(conversation=conversation, role="user", content="We decided RevPilot uses PostgreSQL.")
        result = extract_memory_from_message.run(str(message.id))
        self.assertEqual(result["created"], 1)
        self.assertEqual(MemorySource.objects.count(), 1)

    def test_graph_extraction_deduplicates_technology_entities(self):
        from .models import Conversation, KnowledgeEntity, Message, Project
        project = Project.objects.create(name="RevPilot")
        conversation = Conversation.objects.create(title="Architecture", project=project)
        message = Message.objects.create(conversation=conversation, role="user", content="RevPilot uses PostgreSQL and Redis.")
        result = extract_graph_from_message(message)
        self.assertEqual(result["entities"], 3)
        self.assertEqual(KnowledgeEntity.objects.count(), 3)
        self.assertEqual(KnowledgeEntity.objects.get(name="PostgreSQL").source_messages.get(), message)

    def test_graph_relationships_retrieve_source_grounded_memories(self):
        from .models import Conversation, KnowledgeEntity, MemorySource, Message, Project
        project = Project.objects.create(owner=self.user, name="Atlas")
        conversation = Conversation.objects.create(owner=self.user, title="Atlas architecture", project=project)
        project_message = Message.objects.create(
            conversation=conversation, role="user", content="Atlas uses PostgreSQL."
        )
        database_message = Message.objects.create(
            conversation=conversation, role="user", content="PostgreSQL stores production records."
        )
        extract_graph_from_message(project_message)
        extract_graph_from_message(database_message)
        self.assertTrue(KnowledgeEntity.objects.get(owner=self.user, name="Atlas").outgoing.exists())
        memory = MemoryRecord.objects.create(
            owner=self.user, title="Database location", content="The production data store is PostgreSQL.",
        )
        MemorySource.objects.create(memory=memory, message=database_message)
        with patch.dict("os.environ", {"EMBEDDING_PROVIDER": "local"}):
            results, provider = retrieve_memories(
                "Atlas", MemoryRecord.objects.filter(owner=self.user), limit=5
            )
        self.assertEqual(provider, "hybrid:local-hash-development")
        self.assertIn(memory, results)

    def test_versions_endpoint_returns_history(self):
        self.client.force_authenticate(self.user)
        document = StudyDocument.objects.create(owner=self.user, title="Study", subject="OS", content={"sections": []})
        from .models import DocumentVersion
        DocumentVersion.objects.create(document=document, version=1, content={"sections": []})
        response = self.client.get(f"/api/v1/study/documents/{document.id}/versions/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["versions"][0]["version"], 1)

    def test_graph_traversal_is_bounded(self):
        from .models import KnowledgeEntity, KnowledgeRelationship
        self.client.force_authenticate(self.user)
        first = KnowledgeEntity.objects.create(owner=self.user, name="RevPilot", entity_type="project")
        second = KnowledgeEntity.objects.create(owner=self.user, name="PostgreSQL", entity_type="technology")
        KnowledgeRelationship.objects.create(source=first, target=second, relationship_type="USES")
        response = self.client.get(f"/api/v1/knowledge-graph/entities/{first.id}/traverse/?depth=2")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["entities"]), 2)
