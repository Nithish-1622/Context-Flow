from django.db import migrations
from pgvector.django import HnswIndex, VectorExtension

INDEX = HnswIndex(
    name="memory_embedding_hnsw",
    fields=["embedding"],
    m=16,
    ef_construction=64,
    opclasses=["vector_cosine_ops"],
)


def create_hnsw_index(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.add_index(apps.get_model("contextflow", "MemoryRecord"), INDEX)


def drop_hnsw_index(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.remove_index(apps.get_model("contextflow", "MemoryRecord"), INDEX)


class Migration(migrations.Migration):
    dependencies = [
        ("contextflow", "0004_memoryrecord_supersedes"),
    ]

    operations = [
        VectorExtension(),
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(create_hnsw_index, drop_hnsw_index)],
            state_operations=[
                migrations.AddIndex(
                    model_name="memoryrecord",
                    index=INDEX,
                )
            ],
        ),
    ]
