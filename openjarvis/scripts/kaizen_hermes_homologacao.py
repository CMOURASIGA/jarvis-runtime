"""Teste isolado do importador de habilidades Hermes, sem rede ou alterações locais."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import sys

from openjarvis.skills.importer import SkillImporter
from openjarvis.skills.loader import discover_skills
from openjarvis.skills.parser import SkillParser
from openjarvis.skills.sources.hermes import HermesResolver
from openjarvis.skills.tool_translator import ToolTranslator


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hermes-root", required=True, type=Path,
                        help="Pasta de uma cópia local do repositório Hermes")
    parser.add_argument("--skill", default="weekly-review-planning")
    args = parser.parse_args()
    root = args.hermes_root.resolve()
    if not (root / "skills").is_dir():
        print("ERRO: pasta skills do Hermes não encontrada.")
        return 1
    matches = [s for s in HermesResolver(root).list_skills() if s.name == args.skill]
    if len(matches) != 1:
        print(f"ERRO: esperada uma habilidade; encontradas {len(matches)}.")
        return 1
    print(f"ORIGEM: {matches[0].name} | categoria: {matches[0].category} | commit: {matches[0].commit or 'não identificado'}")
    with TemporaryDirectory(prefix="kaizen-hermes-") as tmp:
        target = Path(tmp)
        result = SkillImporter(SkillParser(), ToolTranslator(), target).import_skill(matches[0])
        if not result.success or result.skipped:
            print("FALHA na importação:", "; ".join(result.warnings))
            return 1
        loaded = [s for s in discover_skills(target) if s.name == args.skill]
        if len(loaded) != 1 or not loaded[0].markdown_content:
            print("FALHA: habilidade importada não foi descoberta com instruções.")
            return 1
        print("PASS: habilidade importada e descoberta em pasta temporária.")
        print("AVISOS:", "; ".join(result.warnings) or "nenhum")
        print("Ferramentas não traduzidas detectadas:", ", ".join(result.untranslated_tools) or "nenhuma pelo verificador automático")
        print("LIMITES: não executa a habilidade, não valida suas ferramentas nem o chat.")
        print("LIMITES: não instala scripts, não conecta contas e não programa lembretes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
