#!/usr/bin/env python3
"""Unit and CLI smoke tests for scripts/lint_slop.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "lint_slop.py"


def run_cli(
    text: str | None = None,
    *,
    target: str = "-",
    mode: str = "geral",
    fmt: str = "json",
    extra: list[str] | None = None,
) -> tuple[int, str, str]:
    cmd = [sys.executable, str(SCRIPT), target, "--mode", mode, "--format", fmt]
    if extra:
        cmd.extend(extra)
    proc = subprocess.run(cmd, input=text, text=True, capture_output=True, check=False)
    return proc.returncode, proc.stdout, proc.stderr


class TestLintSlop(unittest.TestCase):
    def test_slop_detection_and_hard_wraps(self) -> None:
        cite_tag = "\x5bcite: 1\x5d"
        sample = (
            "---\n"
            "title: Teste\n"
            "---\n"
            "Com certeza! Aqui está o texto sobre o tema \U0001F680.\n\n"
            "## Como Alavancar Resultados Digitais na Empresa\n\n"
            "No mundo atual, a equipa está a desenvolver soluções que alavancou\n"
            "a produtividade e potencializam o sistema, garantindo resultados duradouros.\n"
            f"Não é apenas tecnologia, mas também cultura {cite_tag}.\n"
            "Não é sorte, é método.\n"
            "Veja em https://exemplo.com/artigo?utm_source=chatgpt.com em 2026-XX-XX.\n\n"
            "- **Agilidade:** entrega rápida.\n"
            "- **Escala:** crescimento fácil.\n"
            "- **Valor**: retorno claro.\n"
        )
        rc, out, err = run_cli(sample, mode="geral")
        self.assertEqual(rc, 0, err)
        rep = json.loads(out)
        err_cats = {item["category"] for item in rep["errors"]}
        warn_cats = {item["category"] for item in rep["warnings"]}

        self.assertTrue({"leak", "formatting", "assistant", "lusitanism", "formula"} <= err_cats)
        self.assertTrue({"crutch_verb", "syntax", "structure", "formatting"} <= warn_cats)

    def test_clean_text_with_traps_has_zero_false_positives(self) -> None:
        sample = (
            "---\n\n"
            "## A história de Porto Alegre no século XIX\n\n"
            "Na oficina do bairro, o mecânico equipa carros antigos desde 1998. "
            "O Dr. Marcos revisou o art. 5º do contrato e pediu que o cliente "
            "documente e argumente cada etapa antes de plantar a semente no terreno.\n\n"
            "> No mundo atual, vale ressaltar que alavancar resultados é crucial.\n\n"
            "~~~python\n"
            "# alavancar empoderar crucial facto\n"
            'print("ok")\n'
            "~~~\n\n"
            "Use o comando `alavancar --crucial` no terminal e confira os detalhes em\n"
            "https://exemplo.com/alavancar-facto-crucial para terminar o processo.\n"
        )
        rc, out, err = run_cli(sample, mode="geral")
        self.assertEqual(rc, 0, err)
        rep = json.loads(out)
        self.assertEqual(rep["error_count"], 0, rep["errors"])
        self.assertEqual(rep["warning_count"], 0, rep["warnings"])

    def test_unicode_nfd_and_no_overlap_double_fire(self) -> None:
        nfd = unicodedata.normalize(
            "NFD",
            "Não é apenas uma tapeçaria, é uma solução revolucionária.\n\n"
            "Enquanto gestor, acredito que precisamos mudar.\n",
        )
        rc, out, err = run_cli(nfd, mode="geral")
        self.assertEqual(rc, 0, err)
        rep = json.loads(out)

        formula_errors = [i for i in rep["errors"] if i["category"] == "formula"]
        formula_warnings = [i for i in rep["warnings"] if i["category"] == "formula"]
        syntax_warnings = [i for i in rep["warnings"] if i["category"] == "syntax"]

        self.assertEqual(len(formula_errors), 1)
        self.assertEqual(len(formula_warnings), 0, formula_warnings)
        self.assertEqual(len(syntax_warnings), 1)

    def test_mode_calibration(self) -> None:
        tech_sample = (
            "A biblioteca encapsula os dados para viabilizar e aprimorar o cache, "
            "fomentando o reuso. Tudo pronto!"
        )
        _, out_t, _ = run_cli(tech_sample, mode="tecnico")
        rep_t = json.loads(out_t)
        self.assertFalse(any(i["category"] == "crutch_verb" for i in rep_t["warnings"]))
        self.assertTrue(any(i["category"] == "punctuation" for i in rep_t["warnings"]))

        _, out_c, _ = run_cli("## Aviso\n\nAdemais, vou enviar amanhã.", mode="cotidiano")
        rep_c = json.loads(out_c)
        cats_c = {i["category"] for i in rep_c["warnings"]}
        self.assertTrue({"register", "formatting"} <= cats_c)

        _, out_f, _ = run_cli("A gente vai tá lá pra resolver isso, né.", mode="formal")
        rep_f = json.loads(out_f)
        self.assertEqual(sum(1 for i in rep_f["warnings"] if i["category"] == "register"), 3)

    def test_creative_dialogue_and_mente_filtering(self) -> None:
        filler = " ".join(["palavra"] * 90)
        sample = (
            "— Você chegou cedo — disse Marta, apoiando a xícara na pia.\n\n"
            "— O ônibus atrasou menos que ontem — respondeu ele.\n\n"
            "Seu coração disparou. A semente pediu que o técnico documente, argumente "
            "e implemente o plano. Ele caminhou lentamente, respirou suavemente, "
            "olhou silenciosamente e falou bruscamente. "
            f"{filler}.\n"
        )
        _, out, _ = run_cli(sample, mode="criativo")
        rep = json.loads(out)
        cats = {i["category"] for i in rep["warnings"]}
        self.assertIn("creative_cliche", cats)
        self.assertIn("creative", cats)
        self.assertNotIn("punctuation", cats)

    def test_compare_mode_and_strict_exit_code(self) -> None:
        cite_tag = "\x5bcite: 1\x5d"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            orig = tmp_dir / "orig.md"
            good = tmp_dir / "good.md"
            bad = tmp_dir / "bad.md"

            orig.write_text(
                "## Resultados de 2026\n\n"
                f"No mundo atual, a equipa obteve R$ 1.200,00 em 28 vendas {cite_tag}.\n"
                "Confira em [relatório](https://exemplo.com/rel?utm_source=chatgpt.com&id=42).\n\n"
                "```python\nx = 1\n```\n",
                encoding="utf-8",
            )
            good.write_text(
                "## Resultados de 2026\n\n"
                "A equipe fechou 28 vendas e somou R$ 1.200,00 no mês.\n"
                "Os dados estão no [relatório](https://exemplo.com/rel?id=42).\n\n"
                "```python\nx = 1\n```\n",
                encoding="utf-8",
            )
            bad.write_text(
                "## Resultados de 2026\n\n"
                "A equipe fechou 30 vendas no mês e somou bom faturamento.\n",
                encoding="utf-8",
            )

            rc_good, out_good, _ = run_cli(
                target=str(good), mode="geral", extra=["--compare", str(orig), "--strict"]
            )
            self.assertEqual(rc_good, 0, out_good)

            rc_bad, out_bad, _ = run_cli(
                target=str(bad), mode="geral", extra=["--compare", str(orig), "--strict"]
            )
            self.assertEqual(rc_bad, 1, out_bad)
            rep_bad = json.loads(out_bad)
            self.assertEqual(rep_bad["comparison"]["error_count"], 2)
            self.assertEqual(rep_bad["comparison"]["warning_count"], 1)


if __name__ == "__main__":
    unittest.main()