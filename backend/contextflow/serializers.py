from django.conf import settings
from rest_framework import serializers
from .models import Conversation, KnowledgeEntity, KnowledgeRelationship, Message, MemoryRecord, Project, StudyDocument

def validate_project_access(project, context):
    if project is None:
        return project
    request = context.get("request")
    user = getattr(request, "user", None)
    if user and user.is_authenticated and project.owner_id == user.id:
        return project
    if settings.DEBUG and project.owner_id is None:
        return project
    raise serializers.ValidationError("Project is not available to this account.")

class ProjectSerializer(serializers.ModelSerializer):
    conversation_count = serializers.SerializerMethodField()
    memory_count = serializers.SerializerMethodField()
    document_count = serializers.SerializerMethodField()
    technology_stack = serializers.ListField(child=serializers.CharField(max_length=120), required=False)
    decisions = serializers.ListField(child=serializers.CharField(max_length=1000), required=False)
    tasks = serializers.ListField(child=serializers.CharField(max_length=1000), required=False)

    def validate_technology_stack(self, values):
        return [value.strip() for value in values if value.strip()]

    def validate_decisions(self, values):
        return [value.strip() for value in values if value.strip()]

    def validate_tasks(self, values):
        return [value.strip() for value in values if value.strip()]

    def get_conversation_count(self, obj):
        return obj.conversations.count()

    def get_memory_count(self, obj):
        return obj.memories.count()

    def get_document_count(self, obj):
        return obj.documents.count()

    class Meta:
        model = Project
        fields = [
            "id", "name", "description", "architecture", "technology_stack",
            "decisions", "tasks", "owner", "created_at", "updated_at",
            "conversation_count", "memory_count", "document_count",
        ]
        read_only_fields = ["owner", "created_at", "updated_at"]

class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = "__all__"
        read_only_fields = ["created_at", "updated_at"]

class ConversationSerializer(serializers.ModelSerializer):
    messages = serializers.SerializerMethodField()
    project_name = serializers.CharField(source="project.name", read_only=True, allow_null=True)

    def validate_project(self, project):
        return validate_project_access(project, self.context)

    def get_messages(self, obj):
        messages = list(obj.messages.order_by("-created_at")[:100])
        messages.reverse()
        return MessageSerializer(messages, many=True).data
    class Meta:
        model = Conversation
        fields = ["id", "title", "project", "project_name", "owner", "archived_at", "created_at", "updated_at", "messages"]
        read_only_fields = ["owner", "created_at", "updated_at"]

class MemorySerializer(serializers.ModelSerializer):
    source_message_ids = serializers.SerializerMethodField()
    supersedes_id = serializers.UUIDField(read_only=True, allow_null=True)
    project_name = serializers.CharField(source="project.name", read_only=True, allow_null=True)

    def validate_project(self, project):
        return validate_project_access(project, self.context)

    def get_source_message_ids(self, obj):
        return [str(source.message_id) for source in obj.sources.all()]

    class Meta:
        model = MemoryRecord
        fields = "__all__"
        read_only_fields = ["owner", "embedding", "created_at", "updated_at", "supersedes"]

class StudyDocumentSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True, allow_null=True)

    def validate_project(self, project):
        return validate_project_access(project, self.context)

    class Meta:
        model = StudyDocument
        fields = "__all__"
        read_only_fields = ["owner", "created_at", "updated_at"]

class KnowledgeEntitySerializer(serializers.ModelSerializer):
    class Meta:
        model = KnowledgeEntity
        fields = "__all__"
        read_only_fields = ["owner", "created_at", "updated_at"]

class KnowledgeRelationshipSerializer(serializers.ModelSerializer):
    class Meta:
        model = KnowledgeRelationship
        fields = "__all__"
