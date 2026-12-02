#!/usr/bin/env bash
# Create the kb_chunks.embedding vector index (flat; COSINE is chosen per query).
# Usage (Cloud Shell / Git Bash): PROJECT=kural-agent-indu DIM=768 scripts/create_vector_index.sh
# On Windows PowerShell use: uv run python scripts/create_vector_index.py
set -euo pipefail
: "${PROJECT:?set PROJECT}"; DIM="${DIM:-768}"; DATABASE="${DATABASE:-(default)}"
gcloud firestore indexes composite create \
  --project="$PROJECT" --database="$DATABASE" \
  --collection-group=kb_chunks --query-scope=COLLECTION \
  --field-config="field-path=embedding,vector-config={\"dimension\":\"$DIM\",\"flat\":\"{}\"}"  --async
