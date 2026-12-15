import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPT_DIR = Path(__file__).resolve().parent.parent / "scripts"

_spec = importlib.util.spec_from_file_location("lint_slop", SCRIPT_DIR / "lint_slop.py")
assert _spec is not None and _spec.loader is not None
ls = importlib.util.module_from_spec(_spec)
sys.modules["lint_slop"] = ls
_spec.loader.exec_module(ls)


def texts_matching(report, category, detail_sub=None):
    items = report["errors"] + report["warnings"]
    for item in items:
        if item["category"] != category:
            continue
        if detail_sub is None or detail_sub in item["detail"]:
            return item
    return None


class CrutchVerbTest(unittest.TestCase):
    def test_inflection_helpers(self):
        cases = [
            ("Vou endereçar o problema.", "endereçar"),
            ("Ele alavancou a meta.", "alavancar"),
            ("Mergulhamos fundo no tema.", "mergulhar"),
            ("Ela desbloqueou a conta.", "desbloquear"),
            ("Tentaram empoderar a equipe.", "empoderar"),
            ("Isso pode potencializar o efeito.", "potencializar"),
            ("O plano impulsionou o trimestre.", "impulsionar"),
            ("Eles fomentam a pesquisa.", "fomentar"),
            ("O clima catalisou as mudanças.", "catalisar"),
            ("Eles orquestram esse fluxo.", "orquestrar"),
            ("Quero aprimorar o processo.", "aprimorar"),
            ("A regra viabiliza o acesso.", "viabilizar"),
            ("O relatório elucidou o caso.", "elucidar"),
            ("O curso desmistificou a API.", "desmistificar"),
            ("O mito transcendeu gerações.", "transcender"),
            ("O módulo encapsula a lógica.", "encapsular"),
            ("O time professa o método.", "professar"),
            ("O relatório ostenta três erros.", "ostentar"),
            ("A campanha angariou apoio.", "angariar"),
            ("Ele realocou-se para SP.", "realocar-se"),
            ("Empreendeu uma tentativa falha.", "empreender uma tentativa"),
        ]
        for text, key in cases:
            with self.subTest(text=text):
                report = ls.analyze_text(text)
                self.assertIsNotNone(
                    texts_matching(report, "crutch_verb", key),
                    f"expected crutch verb '{key}' in: {text}",
                )

    def test_new_crutch_verbs(self):
        for text, key in [
            ("A palestra promete turbinar seus resultados.", "turbinar"),
            ("O produto vai revolucionar o mercado.", "revolucionar"),
        ]:
            with self.subTest(text=text):
                report = ls.analyze_text(text)
                self.assertIsNotNone(
                    texts_matching(report, "crutch_verb", key),
                    f"expected crutch verb '{key}' in: {text}",
                )

    def test_mode_exemptions(self):
        exempt = [
            ("formal", "fomentar pesquisa básica."),
            ("formal", "aprimorar o texto."),
            ("formal", "viabilizar o cronograma."),
            ("tecnico", "fomentar pesquisa básica."),
            ("tecnico", "aprimorar o texto."),
            ("tecnico", "viabilizar o cronograma."),
            ("tecnico", "encapsular o erro."),
        ]
        for mode, text in exempt:
            with self.subTest(mode=mode, text=text):
                report = ls.analyze_text(text, mode=mode)
                self.assertIsNone(
                    texts_matching(report, "crutch_verb"),
                    f"unexpected crutch flag in mode {mode}: {text}",
                )


class FormulaTest(unittest.TestCase):
    def test_negative_parallelism_errors(self):
        cases = [
            "Não é apenas um site, mas uma plataforma.",
            "Não é só um site, é uma plataforma.",
            "Não se trata apenas de custo, mas também de tempo.",
            "Mais do que um curso, é uma transformação.",
            "Longe de ser um detalhe, é o cerne.",
        ]
        for text in cases:
            with self.subTest(text=text):
                report = ls.analyze_text(text)
                self.assertIsNotNone(
                    texts_matching(report, "formula"),
                    f"expected formula hit in: {text}",
                )

    def test_new_formulas(self):
        cases = [
            "Chegou a hora de agir em vez de ficar parado.",
            "Em vez de depender de outros, faça você mesmo.",
            "A verdade é que ninguém sabe.",
            "O segredo está em praticar todo dia.",
            "E isso muda tudo.",
            "Um método para levar para o próximo nível.",
            "Precisamos construir pontes entre as áreas.",
            "O projeto abre novas portas para a região.",
            "Junte-se a nós e faça a diferença.",
            "Collabore e faça a diferença.",
            "Uma análise aprofundada da bagunça.",
            "O problema está associado a falta de dados.",
            "Isso significa que o prazo vale.",
            "Apesar do fato de que choveu, veio gente.",
        ]
        for text in cases:
            with self.subTest(text=text):
                report = ls.analyze_text(text)
                self.assertTrue(
                    report["errors"] or report["warnings"],
                    f"expected a hit in: {text} -> {report['errors'] + report['warnings']}",
                )

    def test_no_formula_in_plain_text(self):
        report = ls.analyze_text("Ontem choveu na serra. O chão ficou úmido.")
        self.assertIsNone(texts_matching(report, "formula"))


class EmojiTest(unittest.TestCase):
    def test_star_emoji_detected(self):
        report = ls.analyze_text("Avaliação ⭐⭐⭐⭐ para o hotel.")
        self.assertIsNotNone(texts_matching(report, "formatting", "Emoji"))

    def test_skin_tone_modifier_detected(self):
        report = ls.analyze_text("Parabéns 👍🏽 pelo trabalho.")
        self.assertIsNotNone(texts_matching(report, "formatting", "Emoji"))

    def test_plain_arrow_not_flagged(self):
        report = ls.analyze_text("Siga a seta → para o próximo passo.")
        self.assertIsNone(texts_matching(report, "formatting", "Emoji"))


class SentenceSplitTest(unittest.TestCase):
    def test_ex_abbrev_protected(self):
        sents = ls.split_sentences("Há vários ex. Casos de abuso. O problema é real.")
        self.assertEqual(len(sents), 2)

    def test_dr_abbrev_protected(self):
        sents = ls.split_sentences("Disse Dr. Silva que chegaria. Depois sumiu.")
        self.assertEqual(len(sents), 2)

    def test_plain_sentences_split(self):
        sents = ls.split_sentences("Chegou. Sentou. Comemos o almoço.")
        self.assertEqual(len(sents), 3)


class ParseDocTest(unittest.TestCase):
    def test_yaml_frontmatter_skipped(self):
        doc = ls.parse_markdown("---\nname: x\nmode: geral\n---\nTexto prosa.\n")
        self.assertEqual(len(doc.paragraphs), 1)
        self.assertEqual(doc.paragraphs[0].text, "Texto prosa.")
        self.assertEqual(doc.hr_lines, [])

    def test_fenced_code_excluded_from_lint(self):
        text = "Antes.\n\n```\nemoji ⭐ dentro de código\n```\n\nDepois.\n"
        report = ls.analyze_text(text)
        emojis = [w for w in report["errors"] if "Emoji" in w["detail"]]
        self.assertEqual(emojis, [])

    def test_url_inside_code_block_ignored(self):
        text = "Veja isso.\n\n```\nprint('https://ex.com/?utm_source=x')\n```\n"
        doc = ls.parse_markdown(text)
        self.assertEqual(doc.urls, [])

    def test_title_case_heading_flagged(self):
        report = ls.analyze_text("# Como Escrever Um Título Polido\n\nTexto aqui.\n")
        self.assertIsNotNone(texts_matching(report, "formatting", "Title Case"))

    def test_long_list_flagged(self):
        text = "\n".join(f"- item {i}" for i in range(1, 8)) + "\n"
        report = ls.analyze_text(text)
        self.assertIsNotNone(texts_matching(report, "structure", "Long list"))

    def test_blockquote_not_treated_as_prose(self):
        doc = ls.parse_markdown("> citação longa aqui\n\nTexto real.\n")
        self.assertEqual(len(doc.paragraphs), 1)
        self.assertEqual(doc.paragraphs[0].text, "Texto real.")


class CompareTest(unittest.TestCase):
    def check_integrity(self, orig, rev, wanted):
        report = ls.analyze_text(rev)
        cmp_data = ls.compare_documents(orig, report, mode="geral")
        details = [i["detail"] for i in cmp_data["issues"]]
        return all(any(w in d for d in details) for w in wanted), details

    def test_utm_only_url_preserved(self):
        orig = "Leia https://ex.com/p?utm_source=openai&e=1 agora."
        rev = "Leia https://ex.com/p?e=1 agora."
        ok, details = self.check_integrity(orig, rev, [])
        self.assertTrue(ok, details)

    def test_all_query_params_dropped_is_preserved(self):
        orig = "Leia https://ex.com/p?u=1&a=b agora."
        rev = "Leia https://ex.com/p agora."
        ok, details = self.check_integrity(orig, rev, [])
        self.assertTrue(ok, details)

    def test_invented_query_param_flagged(self):
        orig = "Leia https://ex.com/p agora."
        rev = "Leia https://ex.com/p?id=9 agora."
        ok, details = self.check_integrity(orig, rev, ["URL missing"])
        self.assertTrue(ok, details)

    def test_changed_path_flagged(self):
        orig = "Leia https://ex.com/p?a=b agora."
        rev = "Leia https://ex.com/outra?a=b agora."
        ok, details = self.check_integrity(orig, rev, ["URL missing"])
        self.assertTrue(ok, details)

    def test_duplicated_url_count_checked(self):
        orig = "Veja https://ex.com/p e repita https://ex.com/p."
        rev = "Veja https://ex.com/p."
        ok, details = self.check_integrity(orig, rev, ["URL missing"])
        self.assertTrue(ok, details)

    def test_dropped_code_block_flagged(self):
        orig = "Texto.\n\n```\nprint('x')\n```\n"
        rev = "Texto.\n"
        ok, details = self.check_integrity(orig, rev, ["code blocks dropped"])
        self.assertTrue(ok, details)

    def test_code_block_content_change_warns(self):
        orig = "Texto.\n\n```\nprint('x')\n```\n"
        rev = "Texto.\n\n```\nprint('y')\n```\n"
        ok, details = self.check_integrity(orig, rev, ["content differs"])
        self.assertTrue(ok, details)

    def test_salient_number_missing_warns(self):
        orig = "O contrato prevê R$ 5.000 e prazo de 15 dias."
        rev = "O contrato prevê cinco mil e prazo curto."
        ok, details = self.check_integrity(orig, rev, ["Salient numbers missing"])
        self.assertTrue(ok, details)

    def test_heading_count_change_warns(self):
        orig = "# Um\n\nTexto.\n"
        rev = "Texto sem título.\n"
        ok, details = self.check_integrity(orig, rev, ["Heading count changed"])
        self.assertTrue(ok, details)

    def test_length_drift_warns(self):
        orig = " ".join(["palavra"] * 200)
        rev = " ".join(["palavra"] * 100)
        ok, details = self.check_integrity(orig, rev, ["length reduction"])
        self.assertTrue(ok, details)


class CliTest(unittest.TestCase):
    def run_cli(self, args):
        out, err = io.StringIO(), io.StringIO()
        with (
            redirect_stdout(out),
            redirect_stderr(err),
            mock.patch.object(sys, "argv", ["lint_slop.py", *args]),
        ):
            try:
                code = ls.main()
            except SystemExit as exc:  # argparse errors
                code = exc.code if isinstance(exc.code, int) else 1
        return code, out.getvalue(), err.getvalue()

    def write_target(self, text):
        with tempfile.NamedTemporaryFile(
            "w", suffix=".md", encoding="utf-8", delete=False
        ) as fh:
            fh.write(text)
            name = fh.name
        self.addCleanup(lambda: Path(name).unlink(missing_ok=True))
        return name

    def test_file_not_found_exits_2(self):
        code, _, _ = self.run_cli(["missing-file.md"])
        self.assertEqual(code, 2)

    def test_bom_file_frontmatter_ok(self):
        bom = "\ufeff"
        path = self.write_target(f"{bom}---\nname: x\n---\n---\nTítulo aqui.\n")
        code, out, _ = self.run_cli([path])
        self.assertEqual(code, 0)
        self.assertIn("OK", out)

    def test_strict_exits_1_on_errors(self):
        path = self.write_target("Marque a data 2025-XX-XX aqui.\n")
        code, _, _ = self.run_cli([path, "--strict"])
        self.assertEqual(code, 1)

    def test_json_output_has_no_internal_doc(self):
        path = self.write_target("Texto limpo para checagem.\n")
        code, out, _ = self.run_cli([path, "--format", "json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertNotIn("_doc", data)


if __name__ == "__main__":
    unittest.main()
