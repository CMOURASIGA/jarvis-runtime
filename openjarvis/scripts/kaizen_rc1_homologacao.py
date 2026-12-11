"""RC1 local acceptance. Synthetic isolated Windows data only; no inference/network."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = [
    "test_kaizen_vault_windows.py",
    "test_kaizen_memory_windows.py",
    "test_kaizen_documents_windows.py",
    "test_kaizen_agents_windows.py",
    "test_kaizen_tasks_windows.py",
    "test_kaizen_automations_windows.py",
]
def main():
    checks = []
    for name in SCRIPTS:
        try:
            result = subprocess.run([sys.executable, str(ROOT / "scripts" / name)], cwd=ROOT, timeout=120, capture_output=True)
            ok = result.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            ok = False
        checks.append({"test":name,"pass":ok})
        print(f"{'PASS' if ok else 'FAIL'} | {name}", flush=True)
    passed = all(c["pass"] for c in checks)
    report = {"scenario":"HOM-KAI-RC1","verdict":"PASS_LOCAL_COMPONENTS" if passed else "FAIL","checks":checks,
              "manual_pending":["Interface e navegação","Resposta real Ollama","Persistência após reinício","Execução real do agendador"],
              "limitations":"Não testa serviços externos, não acessa dados pessoais, não homologa visualmente nem aprova produção."}
    path = ROOT / "hom-kaizen-rc1-result.json"
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("Relatório:",path)
    return 0 if passed else 1

if __name__ == "__main__":
    sys.exit(main())
