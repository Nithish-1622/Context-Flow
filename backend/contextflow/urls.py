from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import ConversationViewSet, MemoryViewSet, ProjectViewSet, StudyDocumentViewSet, analytics_usage, assemble_context, chat_respond, chat_stream, context_usage, csrf_token, delete_account, document_versions, export_document, generate_study_document, health, knowledge_graph, knowledge_graph_traverse, login_view, logout_view, profile, regenerate_section, register

router = DefaultRouter()
router.register("conversations", ConversationViewSet, basename="conversation")
router.register("projects", ProjectViewSet, basename="project")
router.register("memory", MemoryViewSet, basename="memory")
router.register("study/documents", StudyDocumentViewSet, basename="study-document")
urlpatterns = [path("", include(router.urls)), path("context/assemble/", assemble_context), path("context/usage/", context_usage), path("chat/respond/", chat_respond), path("chat/stream/", chat_stream), path("auth/csrf/", csrf_token), path("auth/register/", register), path("auth/login/", login_view), path("auth/logout/", logout_view), path("auth/profile/", profile), path("auth/delete/", delete_account), path("documents/<str:document_id>/export/", export_document), path("study/generate/", generate_study_document), path("study/documents/<str:document_id>/export/", export_document), path("study/documents/<str:document_id>/sections/<str:section_id>/regenerate/", regenerate_section), path("study/documents/<str:document_id>/versions/", document_versions), path("knowledge-graph/", knowledge_graph), path("knowledge-graph/entities/<uuid:entity_id>/traverse/", knowledge_graph_traverse), path("analytics/usage/", analytics_usage), path("health/", health)]
