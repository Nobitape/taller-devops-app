#!/usr/bin/env bash
# Puntos B y C: crea el repositorio publico, sube main y crea la rama dev.
# Ademas crea feature/demo y release/1.0 para poder probar los jobs de Jenkins.
# Requiere: git y GitHub CLI autenticado (gh auth login).
# Uso: scripts/setup_github.sh <nombre-repo>
set -euo pipefail

REPO="${1:?uso: setup_github.sh <nombre-repo>}"
cd "$(dirname "$0")/.."

git init -b main
git add -A
git commit -m "Proyecto inicial: servicios web (Flask) y auth (FastAPI)"

gh repo create "$REPO" --public --source=. --remote=origin --push

for b in dev feature/demo release/1.0; do
  git checkout -b "$b" main
  git push -u origin "$b"
done
git checkout main
echo ">> Ramas publicadas:"; git branch -r
