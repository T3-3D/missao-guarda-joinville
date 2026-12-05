"""Percursos no HTML servido ao aluno, com rede interceptada pelo SupabaseLocal."""
import json
from datetime import timedelta, date

from playwright.sync_api import expect

from test_fluxo import Navegador, SupabaseLocal


class Piloto(Navegador):
    def setUp(self):
        super().setUp()
        self.page.evaluate("ir('roteiro')")

    def abrir(self, unidade):
        p = self.page
        p.locator(f'.qitem[data-act="unidade"][data-id="{unidade}"]').click()
        p.get_by_role("button", name="Abrir guia do caderno").click()

    def acao(self, nome, valor=None):
        sel = f'[data-guia="{nome}"]'
        if valor is not None:
            sel += f'[data-valor="{valor}"]'
        self.page.locator('#sheet ' + sel).click()

    def preparar(self):
        self.acao("pronta")
        self.acao("conferir")

    def avaliar(self, **respostas):
        p = self.page
        criterios = p.locator('[data-conferencia-guia] select')
        for select in criterios.all():
            nome = select.get_attribute("name")
            valor = respostas.get(nome, {"ajuda":"nenhuma", "memoria":"preservada"}.get(nome,"sim"))
            select.select_option(valor)
        p.get_by_role("button", name="Registrar conferência").click()

    def ultimo(self, unidade):
        return self.page.evaluate("u=>tentativasGuia(u).at(-1)", unidade)

    def pausa(self):
        self.page.get_by_role("button", name="Pausar e fechar").click()

    def sugerido(self):
        return self.page.locator('#view > section:first-of-type [data-guia="abrir"]')

    def portugues_anterior(self):
        self.page.evaluate("""aplicarImportacao({app:'missao-guarda',dados:{config:{
          'estudo-P01':{id:'estudo-P01',em:'2026-10-01',estagio:'praticando',nota:'Caderno de leitura'},
          'estudo-P02':{id:'estudo-P02',em:'2026-10-02',estagio:'praticando',nota:'Caderno de conectivos'}
        }}})""")

    def test_trilha_curta_pausa_e_retorno(self):
        p = self.page
        expect(p.get_by_role("button", name="Abrir recorte", exact=True)).to_have_attribute("data-id","P01")
        self.portugues_anterior()
        for unidade in ("M01","J00","G01","M02"):
            expect(self.sugerido()).to_have_attribute("data-unidade",unidade)
            self.sugerido().click()
            if unidade == "G01":
                expect(p.locator('#sheet a')).to_have_count(0)
                self.acao("memoria","anotada")
            self.acao("pronta")
            if unidade == "M01":
                self.assertFalse(self.ultimo(unidade).get("resultado"))
                p.reload()
                self.sugerido().click()
                expect(p.locator('#sheet')).not_to_contain_text("Lia separou 9")
            self.acao("conferir")
            if unidade == "M01":
                expect(p.locator('#sheet')).to_contain_text("Lia separou 9")
                expect(p.locator('#sheet')).not_to_contain_text("Vão 12 cartões")
            self.avaliar(memoria="parcial")
            self.acao("avancar","B")
            self.preparar()
            self.avaliar()
            r = self.ultimo(unidade)["resultado"]
            self.assertEqual(r["destino"],"seguir")
            if unidade == "G01":
                expect(p.locator('#sheet')).to_contain_text("Última recordação do princípio · parcial")
                self.assertEqual(r["consulta"],"prevista")
            self.acao("seguir")
        expect(self.sugerido()).to_have_count(0)
        expect(p.get_by_role("button", name="Abrir recorte", exact=True)).to_have_attribute("data-parte","P01.leitura")
        self.assertTrue(p.evaluate("""!estudado('M01.fracoes') && contarTentativas()===0 &&
            registroUnidade('P02').nota==='Caderno de conectivos' && treinoDoGuia('M01').length===0"""))

    def test_conta_e_escolha_do_inteiro(self):
        self.abrir("M01")
        self.preparar()
        self.avaliar(inteiro="rever")
        expect(self.page.locator('#sheet')).to_contain_text("instante em que Lia começou")
        self.acao("avancar","B")
        self.preparar()
        self.avaliar(calculo="rever")
        expect(self.page.locator('#sheet')).to_contain_text("Refaça somente a operação")
        self.acao("conta","ok")
        self.assertEqual(self.ultimo("M01")["ajuste"]["calculo"],"ok")
        self.assertEqual(self.ultimo("M01")["resultado"]["criterios"],{"inteiro":"sim","equivalencia":"sim"})
        self.assertEqual(self.page.evaluate("tentativasGuia('M01').length"),2)

    def test_reparo_conceitual_e_reserva_esgotada(self):
        self.abrir("M01")
        self.acao("exemplo")
        self.pausa()
        self.abrir("M01")
        expect(self.page.locator('#sheet')).to_contain_text("Exemplo para estudar")
        self.acao("fim-exemplo")
        self.assertEqual(self.ultimo("M01")["resultado"]["ajuda"],"exemplo")
        self.acao("avancar","B")
        self.preparar()
        self.avaliar(inteiro="rever",calculo="sim")
        expect(self.page.locator('#sheet')).to_contain_text("três caixas")
        self.acao("avancar","V")
        self.preparar()
        self.avaliar(inteiro="duvida")
        expect(self.page.locator('#sheet')).to_contain_text("Habilidade em aberto")
        self.acao("seguir")
        self.assertFalse(self.page.evaluate("unidadeCompleta('M01')"))

    def test_proporcao_direta_e_inversa(self):
        self.abrir("M02")
        self.preparar()
        self.avaliar()
        self.acao("avancar","B")
        self.preparar()
        self.avaliar(inversa="rever")
        r = self.ultimo("M02")["resultado"]
        self.assertEqual(r["criterios"],{"direta":"sim","inversa":"rever"})
        expect(self.page.locator('#sheet')).to_contain_text("24 caixas")
        self.acao("avancar","V")
        expect(self.page.locator('#sheet')).to_contain_text("72 etiquetas")
        expect(self.page.locator('#sheet')).not_to_contain_text("108 etiquetas")

    def test_exposicao_pista_retomada_e_intervalo_local(self):
        p = self.page
        p.clock.set_fixed_time("2026-12-04T23:45:00")
        self.abrir("J00")
        p.get_by_text("Já fiz ou vi esta atividade",exact=True).click()
        self.acao("vista")
        self.assertTrue(self.ultimo("J00")["exposicao"]["declarada"])
        self.assertIsNone(self.ultimo("J00")["resultado"]["diaEstudo"])
        self.acao("avancar","B")
        self.acao("pista")
        expect(p.locator('#sheet')).to_contain_text("§ 1º")
        self.preparar()
        self.avaliar()
        r=self.ultimo("J00")["resultado"]
        self.assertEqual((r["ajuda"],r["consulta"],r["destino"]),("pista","prevista","V"))
        self.acao("avancar","V")
        self.preparar()
        self.avaliar()
        dia=self.ultimo("J00")["resultado"]["diaEstudo"]
        self.acao("seguir")
        p.clock.set_fixed_time((date.fromisoformat(dia)+timedelta(days=3)).isoformat()+"T00:15:00")
        p.evaluate("render()")
        p.locator('#view [data-guia="retomar"]').click()
        self.assertEqual(self.ultimo("J00")["ponto"]["atividade"],"R")
        self.preparar()
        self.avaliar()
        r=self.ultimo("J00")["resultado"]
        self.assertEqual((r["intervalo"],r["ajuda"],r["evidencia"]),(3,"nenhuma","recuperação observada"))
        self.acao("retomar")
        expect(p.locator('#sheet')).to_contain_text("prática conhecida")
        self.preparar()
        self.avaliar()
        r=self.ultimo("J00")["resultado"]
        self.assertEqual(r["intervalo"],0)
        self.assertNotEqual(r["evidencia"],"recuperação observada")

    def test_fonte_offline_e_memoria_antes_da_consulta(self):
        p = self.page
        self.abrir("G01")
        expect(p.locator('#sheet a')).to_have_count(0)
        self.acao("memoria","ausente")
        p.get_by_text("Consultar a lei · arts.",exact=False).click()
        p.get_by_text("Ler na Lei seca deste aparelho").click()
        expect(p.locator('#sheet h4').first).to_have_text("Art. 2")
        self.acao("sem-fonte")
        p.evaluate("delete S.c.leis['lei-13022']; mostrarGuia('G01')")
        expect(p.locator('#sheet')).not_to_contain_text("Ler na Lei seca deste aparelho")
        expect(p.locator('#sheet')).to_contain_text("PDF oficial salvo")
        self.acao("alternar")
        self.assertEqual(self.ultimo("G01")["ponto"]["fase"],"sem-fonte")
        self.assertIsNone(self.ultimo("G01").get("resultado"))
        self.pausa()
        p.locator('#view [data-guia="abrir"][data-unidade="G01"]').click()
        self.acao("fonte")
        self.preparar()
        self.avaliar()
        r=self.ultimo("G01")["resultado"]
        self.assertEqual((r["memoria"],r["criterios"]["categoria"],r["destino"]),("ausente","sim","B"))

    def test_mapa_e_ponto_adiantado(self):
        p = self.page
        self.portugues_anterior()
        self.concluir("C01.caput")
        expect(self.sugerido()).to_have_count(0)
        p.evaluate("""enfileirar('config/recorte-I01.inicial',{k:'set',d:{
          id:'recorte-I01.inicial',em:agoraISO(),proximo:'Retomar no meu caderno'}});render()""")
        expect(p.get_by_role("button",name="Abrir recorte",exact=True)).to_have_attribute("data-id","I01")
        self.abrir("M01")
        self.pausa()
        expect(self.sugerido()).to_have_attribute("data-valor","manual")
        self.sugerido().click()
        self.preparar()
        self.avaliar()
        self.acao("avancar","B")
        self.preparar()
        self.avaliar()
        self.acao("seguir")
        expect(self.sugerido()).to_have_count(0)
        expect(p.get_by_role("button",name="Abrir recorte",exact=True)).to_have_attribute("data-parte","I01.inicial")
        # A ficha tradicional e os recortes irmãos continuam no mapa.
        p.locator('.qitem[data-id="M01"]').click()
        expect(p.locator('#sheet [data-parte="M01.operacoes"]').first).to_be_visible()
        p.get_by_role("button",name="Fechar",exact=True).click()
        p.evaluate("abrirPrincipal('I01.inicial')")
        expect(p.locator('#proximo-estudo')).to_have_value("Retomar no meu caderno")

    def test_dois_aparelhos_restauro_e_versao(self):
        p=self.page
        outro=self.aparelho(celular=False)
        for cliente in (p,outro):
            cliente.context.route("**/rest/v1/**",lambda rota:rota.abort())
            cliente.evaluate("abrirGuia('M01','manual')")
        for cliente,inteiro in ((p,"sim"),(outro,"duvida")):
            self.page=cliente
            self.preparar()
            self.avaliar(inteiro=inteiro)
        self.page=p
        for cliente in (p,outro):
            cliente.context.unroute("**/rest/v1/**")
            cliente.evaluate("flush()")
            cliente.wait_for_function("!Object.keys(S.outbox).length")
        for cliente in (p,outro):
            cliente.evaluate("sincronizar()")
            self.assertEqual(cliente.evaluate("tentativasGuia('M01').length"),1)
            self.assertEqual(set(cliente.evaluate("""registrosGuia('M01').filter(d=>d.tipo==='resultado').map(d=>d.criterios.inteiro)""")),{"duvida","sim"})
        self.assertEqual(p.evaluate("tentativasGuia('M01')[0].resultado.id"),outro.evaluate("tentativasGuia('M01')[0].resultado.id"))
        p.evaluate("exportar()")
        backup=json.loads(p.locator('#export-txt').input_value())
        self.backend=SupabaseLocal()
        novo=self.aparelho()
        for _ in range(2):
            novo.evaluate("b=>aplicarImportacao(b)",backup)
        novo.reload()
        novo.wait_for_function("S.sync==='ok'")
        self.assertEqual(novo.evaluate("registrosGuia('M01').length"),p.evaluate("registrosGuia('M01').length"))
        novo.evaluate("GUIAS.M01.versao++; abrirGuia('M01','manual')")
        expect(novo.locator('#sheet')).to_contain_text("prática conhecida")
        self.assertEqual(novo.evaluate("tentativasGuia('M01')[0].ponto.versao"),2)
        self.assertEqual(novo.evaluate("contarTentativas()"),0)

    def test_papel_nao_conclui_o_pai_e_pratica_opcional(self):
        p=self.page
        self.abrir("M01")
        p.get_by_text("Já fiz ou vi esta atividade",exact=True).click()
        self.acao("papel")
        self.assertEqual(self.ultimo("M01")["resultado"]["evidencia"],"autoconferido")
        self.assertFalse(p.evaluate("estudado('M01.fracoes')"))
        expect(p.locator('#sheet [data-guia="praticar"]')).to_have_count(0)
        self.concluir("M01.fracoes")  # confirmação legada, separada do guia
        p.evaluate("primeiroContato(Q('rlm-11'),{modo:'treino'}); mostrarGuia('M01')")
        self.acao("praticar")
        self.assertEqual(p.evaluate("S.sessao.itens.map(i=>i.q)"),["rlm-10"])
        self.assertEqual(p.evaluate("S.sessao.modo"),"treino")
        self.assertEqual(p.evaluate("tentativasGuia('M01').length"),1)

    def test_retomadas_e_variantes_dos_quatro_guias(self):
        p=self.page
        for unidade in ("M01","J00","G01","M02"):
            with self.subTest(unidade=unidade):
                self.abrir(unidade)
                p.get_by_text("Já fiz ou vi esta atividade",exact=True).click()
                self.acao("papel")
                self.acao("avancar","B")
                self.preparar()
                self.avaliar()
                self.acao("retomar")
                if unidade=="G01":
                    self.acao("memoria","anotada")
                self.preparar()
                self.avaliar()
                r=self.ultimo(unidade)["resultado"]
                self.assertEqual((r["atividade"],r["intervalo"]),("R",0))
                expect(p.locator('#sheet')).to_contain_text("Prática imediata")
                if unidade=="M02":
                    self.assertEqual(set(r["criterios"]),{"limite","inversa"})
                self.acao("retomar")
                if unidade=="G01":
                    self.acao("memoria","anotada")
                self.preparar()
                self.avaliar()
                self.assertEqual(self.ultimo(unidade)["resultado"]["atividade"],"V")
                self.pausa()
        self.assertEqual(p.evaluate("contarTentativas()"),0)

    def test_retomar_so_a_memoria_do_principio(self):
        self.abrir("G01")
        self.acao("memoria","ausente")
        self.preparar()
        self.avaliar()
        self.acao("avancar","B")
        self.preparar()
        self.avaliar()
        self.acao("retomar")
        self.acao("memoria","assistida")
        self.preparar()
        self.avaliar()
        self.page.get_by_role("button",name="Retomar só a lembrança do princípio").click()
        expect(self.page.locator('#sheet a')).to_have_count(0)
        self.acao("memoria","anotada")
        expect(self.page.locator('#sheet')).to_contain_text("Abra o art. 3º")
        self.preparar()
        self.avaliar(memoria="preservada")
        r=self.ultimo("G01")["resultado"]
        self.assertEqual((r["atividade"],r["criterios"],r["memoria"]),("P",{},"preservada"))
        self.assertFalse(self.page.evaluate("atividadeConhecida('G01','V')"))
        self.acao("retomar")
        self.assertEqual(self.ultimo("G01")["ponto"]["atividade"],"V")

    def test_j00_preserva_o_verbo_ao_rever_o_sujeito(self):
        self.abrir("J00")
        self.preparar()
        self.avaliar(regra="sujeito")
        r=self.ultimo("J00")["resultado"]
        self.assertEqual(r["criterios"],{"endereco":"sim","verbo":"sim","sujeito":"rever"})
        self.assertEqual((r["consulta"],r["ajuda"],r["destino"]),("prevista","nenhuma","reparo"))

    def test_repetir_toque_e_reabrir_conferencia(self):
        p=self.page
        self.abrir("J00")
        self.preparar()
        p.reload()
        self.sugerido().click()
        expect(p.locator('#sheet')).to_contain_text("O art. 10, inciso IV")
        for sel in p.locator('[data-conferencia-guia] select[required]').all():
            sel.select_option("sim")
        p.evaluate("""() => {
          const form=document.querySelector('[data-conferencia-guia]');
          form.requestSubmit(); form.requestSubmit();
        }""")
        self.assertEqual(p.evaluate("registrosGuia('J00').filter(d=>d.tipo==='resultado').length"),1)
        self.assertEqual(p.evaluate("registrosGuia('J00').filter(d=>d.tipo==='exposicao').length"),1)
