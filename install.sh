#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"

mkdir -p "$HOME/Ai/scripts" "$HOME/.hermes" \
  "$HOME/.hermes/profiles/study-ops/skills/note-taking/gov-vault-microscope" \
  "$HOME/.hermes/profiles/study-ops/skills/omr-exam-checker" \
  "$HOME/.hermes/profiles/study-ops/skills/mistake-forensics" \
  "$HOME/.hermes/profiles/auditor/skills/note-taking/gov-vault-microscope"

cp "$ROOT/tools/vault_search.py" "$HOME/Ai/scripts/vault_search.py"
cp "$ROOT/tools/omr_grade.py" "$HOME/.hermes/omr_grade.py"
cp "$ROOT/tools/exam_pdf_prep.py" "$HOME/.hermes/exam_pdf_prep.py"
cp "$ROOT/tools/sarvam_media.py" "$HOME/.hermes/sarvam_media.py"
chmod +x "$HOME/Ai/scripts/vault_search.py" "$HOME/.hermes/omr_grade.py" "$HOME/.hermes/exam_pdf_prep.py" "$HOME/.hermes/sarvam_media.py"

cp "$ROOT/skills/study-ops/gov-vault-microscope/SKILL.md" "$HOME/.hermes/profiles/study-ops/skills/note-taking/gov-vault-microscope/SKILL.md"
cp "$ROOT/skills/study-ops/omr-exam-checker/SKILL.md" "$HOME/.hermes/profiles/study-ops/skills/omr-exam-checker/SKILL.md"
cp "$ROOT/skills/study-ops/mistake-forensics/SKILL.md" "$HOME/.hermes/profiles/study-ops/skills/mistake-forensics/SKILL.md"
cp "$ROOT/skills/auditor/gov-vault-microscope/SKILL.md" "$HOME/.hermes/profiles/auditor/skills/note-taking/gov-vault-microscope/SKILL.md"

echo "✅ Installed scripts and skills. (Review prompts/ manually before overwriting AGENTS.md or SOUL.md.)"
