from django.contrib import admin
from .models import Conversation, ContextSnapshot, KnowledgeEntity, KnowledgeRelationship, MemoryRecord, Message, Project, StudyDocument

admin.site.register([Project, Conversation, Message, MemoryRecord, KnowledgeEntity, KnowledgeRelationship, StudyDocument, ContextSnapshot])
