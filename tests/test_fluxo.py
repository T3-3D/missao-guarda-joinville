"""Ensaios do HTML distribuído. Requer Playwright para Python e Chromium."""
import base64
import json
import os
from pathlib import Path
import shutil
import time
import unittest
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


HTML = Path(__file__).resolve().parents[1] / "index.html"
UID = "00000000-0000-4000-8000-000000000001"


class SupabaseLocal:
    """Subset de Auth e PostgREST usado pelo app, compartilhado entre navegadores isolados."""

    def __init__(self):
        self.rows = {}

    def route(self, route):
        req = route.request
        url = urlsplit(req.url)
        if req.url == "https://app.test/":
            return route.fulfill(path=HTML, content_type="text/html")
        if url.path == "/auth/v1/token":
            user = {"id": UID, "email": "aluno@example.test"}
            exp = int(time.time()) + 3600
            payload = {"sub": UID, "role": "authenticated", "exp": exp}
            def encode(data):
                return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")
            token = encode({"alg": "HS256"}) + "." + encode(payload) + ".c2ltdWxhZG8"
            return route.fulfill(json={"access_token": token, "refresh_token": "teste",
                                       "expires_in": 3600, "expires_at": exp,
                                       "token_type": "bearer", "user": user})
        if url.path != "/rest/v1/mg_documents":
            return route.abort()
        filters = {k: v[0][3:] for k, v in parse_qs(url.query).items() if v[0].startswith("eq.")}
        if req.method == "POST":
            doc = req.post_data_json
            key = (doc["user_id"], doc["collection"], doc["document_id"])
            if key in self.rows:
                return route.fulfill(status=409, json={"code": "23505"})
            self.rows[key] = doc
            return route.fulfill(status=201, json=[doc])
        rows = [row for row in self.rows.values() if all(str(row[k]) == v for k, v in filters.items())]
        if req.method == "PATCH":
            for row in rows:
                row.update(req.post_data_json)
        return route.fulfill(json=rows)


class Fluxo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.backend = SupabaseLocal()
        self.errors = []
        self.page = self.aparelho()

    def tearDown(self):
        for ctx in self.browser.contexts:
            ctx.close()
        self.assertEqual(self.errors, [])

    def aparelho(self, celular=True):
        ctx = self.browser.new_context(viewport={"width": 390 if celular else 1280, "height": 844}, is_mobile=celular, has_touch=celular)
        ctx.route("**/*", self.backend.route)
        p = ctx.new_page()
        p.on("pageerror", lambda e: self.errors.append(str(e)))
        p.set_default_timeout(5000)
        p.goto("https://app.test/")
        p.locator("#mg-email").fill("aluno@example.test")
        p.locator("#mg-password").fill("teste-local")
        p.locator("#mg-login-button").click()
        p.wait_for_function("S.sync==='ok'")
        return p

    def concluir(self, *partes):
        self.page.evaluate("""partes => {
          for(const [i,parte] of partes.entries()){
            const id='conclusao-'+parte;
            enfileirar('config/'+id,{k:'set',d:{id,em:new Date(Date.now()+i).toISOString()}});
          }
          render();
        }""", list(partes))

    def test_01_sequencia_continuidade_legado(self):
        p = self.page
        self.assertEqual(p.evaluate("S.c.baseQ.length"), 239)
        self.assertTrue(p.evaluate("""() => {
          const ids=[...ORDEM_ESTUDO,...RESERVA_ESTUDO];
          return ids.length===39 && new Set(ids).size===39 && ROADMAP.unidades.every(u=>
            ids.includes(u.id) && u.prerequisitos.every(id=>ids.indexOf(id)<ids.indexOf(u.id)));
        }"""))
        expect(p.get_by_text("Sem questões compatíveis", exact=False)).to_be_visible()
        p.get_by_role("button", name="Continuar pelo roteiro").click()
        p.evaluate("""() => aplicarImportacao({app:'missao-guarda',dados:{config:{
          'estudo-P01':{em:'2025-02-01',estagio:'praticando',nota:'Caderno antigo',proximo:'página 3'}
        }}})""")
        p.get_by_role("button", name="Abrir recorte").click()
        expect(p.get_by_text("Caderno antigo", exact=True)).to_be_visible()
        self.assertFalse(p.evaluate("unidadeCompleta('P01')"))
        p.locator("#proximo-estudo").fill("Página 4 do caderno")
        p.get_by_role("button", name="Salvar ponto de parada").click()
        p.reload()
        p.wait_for_function("S.sync==='ok'")
        expect(p.get_by_text("Ponto de parada · Página 4 do caderno")).to_be_visible()
        p.get_by_role("button", name="Abrir recorte").click()
        p.get_by_role("button", name="Confirmar estudo inicial deste recorte").click()
        self.assertEqual(p.evaluate("continuarEstudo().parte.id"), "P01.inferencia")
        self.concluir("P01.inferencia")
        self.assertEqual(p.evaluate("continuarEstudo().parte.unidade"), "M01")
        self.assertEqual(p.evaluate("registroUnidade('P01').nota"), "Caderno antigo")

    def test_fila_celular_continua_apos_dez_sem_roteiro(self):
        p = self.page
        p.locator('.aba[data-go="questoes"]').click()
        expect(p.locator('#view .kpi .v')).to_have_text(['239', '0', '0'])
        expect(p.locator('#view .qitem')).to_have_count(10)
        preview = p.locator('#view .qitem').evaluate_all('els => els.map(el => el.dataset.id)')
        p.get_by_role('button', name='Iniciar treino contínuo').click()
        self.assertEqual(p.evaluate('S.sessao.itens.map(i => i.q)'), preview)
        self.assertGreater(len(p.evaluate('Array.from(new Set(S.sessao.itens.map(i => Q(i.q).materia)))')), 1)
        for qid in preview:
            self.assertEqual(p.evaluate('S.sessao.atual'), qid)
            p.locator('#player [data-act="sel"][data-l="A"]').click()
            p.get_by_role('button', name='Tenho certeza').click()
            p.get_by_role('button', name='Próxima', exact=True).click()
        segundo = p.evaluate('S.sessao.itens.map(i => i.q)')
        self.assertEqual(len(segundo), 10)
        self.assertTrue(set(preview).isdisjoint(segundo))
        expect(p.locator('#player .enun')).to_be_visible()
        expect(p.locator('#player .p-topo')).to_contain_text('229 faltam')
        p.locator('#player [data-act="sair"]').click()
        expect(p.locator('#view .kpi .v')).to_have_text(['229', '10', '0'])
        self.assertFalse(p.evaluate('!!planoDoDia(hoje())'))

    def test_fila_prioridades_e_importacao_sem_estudo(self):
        p = self.page
        p.clock.set_fixed_time('2026-12-01T15:00:00Z')
        p.evaluate("""() => {
          importarLoteValidado(validarLote(JSON.stringify(exemploLote('V03'))));
          registrarTentativa('usr-meu-lote-001','A',false,true,1,'t');
          registrarTentativa('port-03',Q('port-03').correta,true,false,1,'t');
          registrarTentativa('port-04',Q('port-04').correta,true,true,1,'t');
        }""")
        p.clock.set_fixed_time('2026-12-06T15:00:00Z')
        p.locator('.aba[data-go="questoes"]').click()
        expect(p.locator('#view .kpi .v')).to_have_text(['237','3','2'])
        self.assertEqual(p.evaluate('filaQuestoes(bancoAtivo()).slice(0,2).map(q=>q.id)'),
                         ['usr-meu-lote-001','port-03'])
        self.assertEqual(p.evaluate('filaQuestoes(bancoAtivo()).at(-1).id'), 'port-04')
        self.assertFalse(p.evaluate("emMissao(Q('usr-meu-lote-001'))"))
        p.locator('#f-materia').select_option('Legislação de Joinville')
        p.locator('[data-act="qunidade"]').select_option('V03')
        p.get_by_role('button', name='Iniciar treino contínuo').click()
        self.assertEqual(p.evaluate('S.sessao.itens.map(i=>i.q)'), ['usr-meu-lote-001'])
        p.locator('#player [data-act="sel"][data-l="A"]').click()
        p.get_by_role('button', name='Tenho certeza').click()
        p.get_by_role('button', name='Concluir', exact=True).click()
        expect(p.get_by_text('Treino concluído')).to_be_visible()
        p.get_by_role('button', name='Voltar ao início').click()
        p.locator('.aba[data-go="hoje"]').click()
        p.locator('.aba[data-go="questoes"]').click()
        expect(p.locator('#f-materia')).to_have_value('')
        expect(p.locator('[data-act="qunidade"]')).to_have_value('')
        expect(p.locator('#view .qitem')).to_have_count(10)

    def test_fila_recorte_futuro_e_lote_parcial(self):
        p = self.page
        p.evaluate("ir('questoes')")
        p.locator('[data-act="qunidade"]').select_option('J00')
        p.locator('#view .qitem').first.click()
        self.assertCountEqual(p.evaluate('S.sessao.itens.map(i=>i.q)'),
                              ['l13022-22','l13022-31','l13022-25','l13022-26'])
        p.locator('#player [data-act="sair"]').click()
        p.locator('#f-materia').select_option('Língua Portuguesa')
        p.get_by_role('button', name='Iniciar treino contínuo').click()
        p.evaluate("""() => {
          for(let i=0; i<10; i++){
            S.sessao.sel = PRIMEIRO_CONTATO;
            responder(false, false);
          }
        }""")
        self.assertEqual(p.evaluate('S.sessao.itens.length'), 5)
        self.assertTrue(p.evaluate("S.sessao.itens.every(i=>Q(i.q).materia==='Língua Portuguesa')"))
        self.assertEqual(p.evaluate('contagemBanco(bancoAtivo()).feitas'), 0)

    def test_j00_da_leitura_ate_a_revisao_do_mesmo_erro(self):
        p = self.page
        p.clock.set_fixed_time("2026-12-07T15:00:00Z")
        p.locator('.aba[data-go="roteiro"]').click()
        p.locator('#view [data-act="unidade"][data-id="J00"]:not([data-parte])').click()
        ficha = p.get_by_role("dialog")
        expect(ficha.get_by_text("Tarefa", exact=True)).to_be_visible()
        expect(ficha).to_contain_text("idade mínima")
        ficha.get_by_text("Ler trecho no app", exact=True).click()
        expect(ficha.locator("details[open]")).to_contain_text("Art. 10.")
        expect(ficha.locator("details[open]")).to_contain_text("Parágrafo único.")
        expect(ficha.get_by_role("button", name="Praticar este recorte (0)")).to_be_disabled()
        ficha.get_by_role("button", name="Confirmar estudo inicial deste recorte").click()
        pratica = ficha.get_by_role("button", name="Praticar este recorte (1)")
        expect(pratica).to_be_in_viewport()
        pratica.click()
        enunciado = p.locator("#player .enun").inner_text()
        self.assertEqual(p.evaluate("S.sessao.atual"), "l13022-22")
        p.locator('#player [data-act="sel"][data-l="A"]').click()
        p.get_by_role("button", name="Estou na dúvida").click()
        expect(p.get_by_role("heading", name="Errado")).to_be_visible()
        expect(p.locator("#player .fb")).to_contain_text("Volta para revisão amanhã")
        p.get_by_role("button", name="Concluir", exact=True).click()
        p.get_by_role("button", name="Voltar ao início").click()
        p.locator('.aba[data-go="erros"]').click()
        expect(p.locator('#view [data-act="eabrir"] .qtxt')).to_have_text(enunciado)
        expect(p.get_by_role("button", name="Nada vence hoje")).to_be_disabled()
        p.wait_for_function("Object.keys(S.outbox).length === 0")

        p.clock.set_fixed_time("2026-12-08T15:00:00Z")
        p.reload()
        p.wait_for_function("S.sync === 'ok'")
        p.locator('.aba[data-go="erros"]').click()
        p.get_by_role("button", name="Revisar 1 vencida").click()
        expect(p.locator("#player .enun")).to_have_text(enunciado)
        expect(p.locator("#player").get_by_text("Revisão", exact=True)).to_be_visible()
        self.assertEqual(p.evaluate("S.sessao.atual"), "l13022-22")
        self.assertEqual(p.evaluate("S.est['l13022-22'].erros"), 1)

    def test_j00_recortes_liberam_apenas_as_questoes_da_leitura(self):
        p = self.page
        p.locator('.aba[data-go="roteiro"]').click()
        p.locator('#view [data-act="unidade"][data-id="J00"]:not([data-parte])').click()
        ficha = p.get_by_role("dialog")
        for parte, artigo, trecho, ids in [
            ("regra", "15", "§ 1º", ["l13022-31"]),
            ("aplicacao", "12", "§ 3º", ["l13022-25", "l13022-26"]),
        ]:
            with self.subTest(parte=parte):
                ficha.locator(f'[data-act="unidade"][data-parte="J00.{parte}"]').click()
                ficha.get_by_text("Ler trecho no app", exact=True).click()
                texto = ficha.locator("details[open]")
                expect(texto).to_contain_text("Art. " + artigo + ".")
                expect(texto).to_contain_text(trecho)
                if parte == "regra":
                    expect(texto).not_to_contain_text("§ 2º")
                ficha.get_by_role("button", name="Confirmar estudo inicial deste recorte").click()
                ficha.get_by_role("button", name=f"Praticar este recorte ({len(ids)})").click()
                self.assertCountEqual(p.evaluate("S.sessao.itens.map(i => i.q)"), ids)
                p.locator('#player [data-act="sair"]').click()
                p.locator('#view [data-act="unidade"][data-id="J00"]:not([data-parte])').click()
        self.assertFalse(p.evaluate("emMissao(Q('l13022-22'))"))
        self.assertFalse(p.evaluate("emMissao(Q('l13022-21'))"))
        self.assertFalse(p.evaluate("emMissao(Q('l13022-23'))"))

    def test_02_03_09_parcial_extras_e_limites(self):
        p = self.page
        self.concluir("P01.leitura", "P01.inferencia", "P02.conectivos")
        p.locator('[data-act="minima"]').click()
        ids = p.evaluate("S.sessao.itens.map(i=>i.q)")
        self.assertEqual(len(ids), 3)
        self.assertIn(ids[0], ["port-03", "port-04"])
        self.assertTrue(set(ids) <= {"port-01", "port-09", "port-03", "port-04"})
        p.evaluate("fecharSessao(); maisCinco()")
        self.assertEqual(set(p.evaluate("S.sessao.itens.map(i=>i.q)")), {"port-01", "port-09", "port-03", "port-04"})
        p.evaluate("fecharSessao(); iniciarMissao('completa')")
        self.assertEqual(p.evaluate("S.sessao.itens.length"), 4)
        self.assertEqual(p.evaluate("S.c.treino.filter(emMissao).length"), 4)
        self.concluir("P02.sentido", "P02.referencias")
        self.assertEqual(p.evaluate("S.c.treino.filter(emMissao).length"), 8)
        self.assertFalse(p.evaluate("emMissao(Q('cf5-01'))"))

    def test_04_10_importacao_requisitos_e_conferencia(self):
        p = self.page
        self.assertEqual(p.evaluate("""() => {
          const lote=JSON.stringify(exemploLote('P02'));
          const entrada=validarLote(lote);
          return [importarLoteValidado(entrada),importarLoteValidado(entrada)];
        }"""), [1, 0])
        qid = "usr-meu-lote-001"
        self.assertFalse(p.evaluate("Q('usr-meu-lote-001').em_missoes"))
        p.evaluate("ir('questoes')")
        p.get_by_text("Gerenciar 1 questão adicionada").click()
        p.locator('[data-campo="habilitada"]').check()
        self.assertFalse(p.evaluate("emMissao(Q('usr-meu-lote-001'))"))
        p.get_by_text("Gerenciar 1 questão adicionada").click()
        p.get_by_role("button", name="Conferir vínculo", exact=True).click()
        p.locator('[name="partes"]').select_option(["P02.sentido", "P01.leitura"])
        p.get_by_role("button", name="Confirmar vínculo ao conteúdo").click()
        self.concluir("P02.sentido")
        self.assertFalse(p.evaluate("emMissao(Q('usr-meu-lote-001'))"))
        self.concluir("P01.leitura")
        self.assertTrue(p.evaluate("emMissao(Q('usr-meu-lote-001'))"))
        p.get_by_text("Gerenciar 1 questão adicionada").click()
        p.get_by_role("button", name="Conferir vínculo", exact=True).click()
        p.locator('[name="partes"]').select_option("inteira")
        p.get_by_role("button", name="Confirmar vínculo ao conteúdo").click()
        self.assertFalse(p.evaluate("emMissao(Q('usr-meu-lote-001'))"))
        self.concluir("P02.conectivos", "P02.referencias")
        self.assertTrue(p.evaluate("emMissao(Q('usr-meu-lote-001'))"))
        p.evaluate("id=>mudarQuestaoExtra(id,'ativa',false)", qid)
        self.assertFalse(p.evaluate("emMissao(Q('usr-meu-lote-001'))"))
        self.assertFalse(p.evaluate("emMissao(Q('port-06'))"))
        self.assertTrue(p.evaluate("emMissao(Q('port-01'))"))
        self.assertTrue(p.evaluate("""() => {
          const lote=exemploLote('P01'); lote.questoes[0].correta='F';
          try {validarLote(JSON.stringify(lote));return false;} catch {return true;}
        }"""))

    def test_primeiro_contato_so_suspende_a_revisao_registrada(self):
        p = self.page
        self.concluir("P01.leitura")
        # O catálogo já tem port-01 na revisão 2. Simula o histórico da edição anterior.
        p.evaluate("""primeiroContato({...Q('port-01'),revisao:1},{modo:'treino'})""")
        anterior = p.evaluate("contatos('port-01')[0]")
        p.locator('[data-act="minima"]').click()
        self.assertIn("port-01", p.evaluate("S.sessao.itens.map(i=>i.q)"))
        p.evaluate("fecharSessao(); primeiroContato(Q('port-01'),{modo:'treino'},false)")
        atual = p.evaluate("contatoPendente(Q('port-01'))")
        self.assertEqual(atual["rv"], 2)
        # Um registro da versão antiga pode chegar de outro aparelho após o atual.
        p.evaluate("""primeiroContato({...Q('port-01'),revisao:1},{modo:'treino'})""")
        # Uma liberação feita por um cliente antigo continua vinculada ao evento citado.
        p.evaluate("""() => {
          const id='liberacao-port-01', contato=contatos('port-01').at(-1).id;
          enfileirar('config/'+id,{k:'set',d:{id,em:agoraISO(),contato}});
        }""")
        self.assertEqual(p.evaluate("contatoPendente(Q('port-01')).id"), atual["id"])
        self.assertFalse(p.evaluate("emMissao(Q('port-01'))"))
        p.evaluate("liberarContato(Q('port-01'))")
        self.assertTrue(p.evaluate("emMissao(Q('port-01'))"))
        self.assertIsNone(p.evaluate("contatoPendente({...Q('port-01'),revisao:1})"))
        self.assertEqual(p.evaluate("contatos('port-01')[0]"), anterior)
        self.assertEqual(p.evaluate("contarTentativas()"), 0)

    def test_pratica_de_importada_pelo_recorte_com_missoes_desligadas(self):
        p = self.page
        qid = "usr-meu-lote-001"
        p.evaluate("""() => {
          importarLoteValidado(validarLote(JSON.stringify(exemploLote('P02'))));
          const id='vinculo-usr-meu-lote-001';
          enfileirar('config/'+id,{k:'set',d:{id,em:agoraISO(),unidade:'P02',
            partes:['P02.sentido','P02.referencias']}});
        }""")
        self.concluir("P02.sentido")
        p.evaluate("abrirUnidade('P02','P02.sentido')")
        botao = p.locator('[data-act="treinar-parte"]')
        expect(botao).to_have_text("Praticar este recorte (2)")
        self.concluir("P02.referencias")
        p.evaluate("abrirUnidade('P02','P02.sentido')")
        expect(botao).to_have_text("Praticar este recorte (3)")
        botao.click()
        self.assertIn(qid, p.evaluate("S.sessao.itens.map(i=>i.q)"))
        p.evaluate("fecharSessao(); iniciarMissao('completa')")
        self.assertNotIn(qid, p.evaluate("S.sessao.itens.map(i=>i.q)"))
        p.evaluate("""id=>{
          fecharSessao(); primeiroContato(Q(id),{modo:'treino'});
          abrirUnidade('P02','P02.sentido');
        }""", qid)
        expect(botao).to_have_text("Praticar este recorte (2)")
        botao.click()
        self.assertNotIn(qid, p.evaluate("S.sessao.itens.map(i=>i.q)"))
        self.assertFalse(p.evaluate("id=>Q(id).em_missoes", qid))

    def test_inventario_e_dois_requisitos_embutidos(self):
        p = self.page
        self.assertTrue(p.evaluate("""Object.entries(VINCULOS_CONFERIDOS).every(([id,[rv,...partes]])=>
          (Q(id)?.revisao||1)===rv && !!Q(id) && partes.length && partes.every(id=>recortes.has(id)))"""))
        ambiguas = p.evaluate("""S.c.baseQ.filter(q=>ROADMAP.unidades.filter(u=>u.assuntos.includes(q.assunto)).length>1)
          .map(q=>[q.id,requisitosQuestao(q)])""")
        self.assertEqual(dict(ambiguas), {"port-01":["P01.leitura"], "port-06":[],
                                         "port-09":["P01.leitura"], "port-13":["P05.crase"]})
        self.concluir("M03.taxa")
        self.assertFalse(p.evaluate("emMissao(Q('rlm-08'))"))
        self.concluir("M04.equacao")
        self.assertTrue(p.evaluate("emMissao(Q('rlm-08'))"))
        self.assertFalse(p.evaluate("emMissao({...Q('rlm-08'),revisao:2})"))

    def test_05_06_revisoes_e_missao_antiga(self):
        p = self.page
        self.concluir("P01.leitura")
        p.evaluate("""() => {
          const dia=hoje(), passado=somaDias(dia,-3);
          aplicarImportacao({app:'missao-guarda',dados:{
            estado:{'cf5-01':{tent:[{r:'?',ok:false,d:passado+'T12:00:00Z'}]},
                    'port-09':{tent:[{r:'?',ok:false,d:passado+'T12:00:00Z'}]},
                    'cf5-02':{t:{old:{d:agoraISO(),dia,r:'A',ok:false,x:'m:'+dia}}}},
            dias:{[dia]:{tipo:'minima',itens:[{q:'cf5-02'},{q:'cf5-01'},{q:'port-01'}]}}
          }});
        }""")
        self.assertEqual(p.evaluate("vencidas().map(e=>e.qid)"), ["port-09"])
        self.assertEqual(p.evaluate("contarTentativas()"), 3)
        self.assertEqual(p.evaluate("diaHoje().itens.map(i=>[i.q,i.feito])"), [["cf5-02", True], ["port-01", False]])
        p.get_by_role("button", name="Continuar missão").click()
        self.assertEqual(p.evaluate("S.sessao.atual"), "port-01")
        p.evaluate("definirContestacao('port-01','Conferir');render()")
        self.assertTrue(p.evaluate("S.sessao.fim"))
        self.assertEqual(p.evaluate("contarTentativas()"), 3)
        p.evaluate("fecharSessao(); iniciarMissao('completa')")
        self.assertEqual(p.evaluate("S.sessao.atual"), "port-09")

    def test_07_08_12_contato_correcao_e_retorno(self):
        p = self.page
        self.concluir("C01.caput")
        p.locator('[data-act="minima"]').click()
        contato = p.get_by_role("button", name="Ainda não estudei")
        self.assertGreaterEqual(contato.bounding_box()["height"], 44)
        self.assertGreater(contato.locator("span").bounding_box()["width"], 100)
        contato.click()
        p.get_by_role("button", name="Ver a resposta").click()
        expect(p.get_by_role("heading", name="Primeiro contato")).to_be_visible()
        self.assertEqual(p.evaluate("contarTentativas()"), 0)
        self.assertEqual(p.evaluate("contatos('cf5-01').map(c=>[c.rv,c.respostaVista])"), [[1, True]])
        p.get_by_text("Comparar alternativas", exact=True).click()
        expect(p.get_by_text("O caput inclui os estrangeiros residentes", exact=False)).to_be_visible()
        p.get_by_text("Fundamento e fonte", exact=True).click()
        p.get_by_role("button", name="Ver o artigo inteiro").first.click()
        expect(p.locator(".art-inline").first).to_be_visible()
        p.get_by_role("button", name="Concluir", exact=True).click()
        self.assertEqual(p.locator(".fim .kpi .v").all_text_contents(), ["0", "0", "1"])
        p.get_by_role("button", name="Parar por hoje").click()
        self.assertFalse(p.evaluate("emMissao(Q('cf5-01'))"))
        p.evaluate("abrirSessao({modo:'treino',ids:['cf5-01'],titulo:'Livre'})")
        expect(p.get_by_text("Resposta já vista", exact=True)).to_be_visible()
        p.get_by_role("button", name="Não consegui responder").click()
        p.get_by_role("button", name="Ver a resposta").click()
        self.assertEqual(p.evaluate("S.est['cf5-01'].proxima"), p.evaluate("somaDias(hoje(),1)"))
        self.assertEqual(p.evaluate("S.est['cf5-01'].erros"), 1)
        p.get_by_text("Comparar alternativas", exact=True).click()
        expect(p.get_by_text("O caput inclui os estrangeiros residentes", exact=False)).to_be_visible()
        p.locator('[data-act="base-questao"]').click()
        expect(p.get_by_role("dialog")).to_be_visible()
        self.assertEqual(p.evaluate("S.rota"), "roteiro")
        self.assertTrue(p.evaluate("document.documentElement.scrollWidth<=window.innerWidth"))
        p.get_by_role("button", name="Estudei a base · liberar esta questão").click()
        self.assertTrue(p.evaluate("emMissao(Q('cf5-01'))"))

    def test_contato_sem_abrir_correcao(self):
        p = self.page
        self.concluir("C01.caput")
        p.evaluate("""adicionarAoPlano(hoje(),'minima',[{q:'cf5-01'},{q:'cf5-02'}]); render()""")
        dia = p.evaluate("hoje()")
        p.get_by_role("button", name="Continuar missão").click()
        p.get_by_role("button", name="Ainda não estudei").click()
        p.get_by_role("button", name="Registrar e seguir").click()
        self.assertEqual(p.locator(".fim .kpi .v").all_text_contents(), ["0", "0", "1"])
        self.assertFalse(p.evaluate("contatos('cf5-01')[0].respostaVista"))
        self.assertFalse(p.evaluate("emMissao(Q('cf5-01'))"))
        p.clock.set_fixed_time("2030-02-15T15:00:00Z")
        self.assertTrue(p.evaluate("dia=>planoDoDia(dia).concluida", dia))
        self.assertEqual(p.evaluate("contarTentativas()"), 0)

    def test_pendencia_no_dia_seguinte_e_concorrencia(self):
        p = self.page
        outro = self.aparelho(celular=False)
        self.concluir("C01.caput")
        p.evaluate("""primeiroContato(Q('cf5-01'),{modo:'treino'})""")
        p.wait_for_function("!Object.keys(S.outbox).length")
        # O outro aparelho ainda não recebeu a conclusão. Sua nota independente
        # deve sobreviver ao envio e a confirmação anterior também.
        outro.evaluate("""() => {
          const id='recorte-C01.caput';
          enfileirar('config/'+id,{k:'set',d:{id,em:agoraISO(),nota:'Retomei no caderno'}});
        }""")
        outro.wait_for_function("!Object.keys(S.outbox).length")
        outro.evaluate("sincronizar()")
        outro.clock.set_fixed_time("2030-02-15T15:00:00Z")
        self.assertTrue(outro.evaluate("estudado('C01.caput')"))
        self.assertEqual(outro.evaluate("registroParte('C01.caput').nota"), "Retomei no caderno")
        self.assertEqual(outro.evaluate("S.c.treino.filter(emMissao).length"), 0)
        self.assertEqual(outro.evaluate("vencidas().length"), 0)
        self.assertEqual(outro.evaluate("contarTentativas()"), 0)

    def test_11_backup_restauracao_segundo_aparelho(self):
        p = self.page
        self.concluir("P02.sentido")
        p.evaluate("""() => {
          importarLoteValidado(validarLote(JSON.stringify(exemploLote('P02'))));
          enfileirar('config/recorte-P02.conectivos',{k:'set',d:{id:'recorte-P02.conectivos',em:agoraISO(),proximo:'Caderno p. 5'}});
          definirNota('port-04','observação');definirContestacao('port-04','conferir');
          registrarTentativa('port-05','C',true,true,4,'t');
          primeiroContato(Q('port-12'),{modo:'treino'});
          enfileirar('taf/t01',{k:'set',d:{id:'t01',valor:3,data:hoje(),prova:'teste'}});
          adicionarAoPlano(hoje(),'minima',[{q:'port-05',rev:false}]);
        }""")
        p.evaluate("flush()")
        p.wait_for_function("!Object.keys(S.outbox).length")
        with p.expect_download() as arquivo:
            p.evaluate("exportar()")
        pacote = json.loads(arquivo.value.path().read_text())
        self.assertEqual(pacote, json.loads(p.locator("#export-txt").input_value()))
        segundo = self.aparelho(celular=False)
        self.assertEqual(segundo.evaluate("contarTentativas()"), 1)
        self.assertEqual(segundo.evaluate("continuarEstudo().parte.id"), "P02.conectivos")
        self.assertTrue(segundo.evaluate("!!contatoPendente(Q('port-12'))"))
        self.backend = SupabaseLocal()
        restaurado = self.aparelho()
        restaurado.evaluate("S.ui.prog='dados'; ir('progresso')")
        restaurado.locator("#arquivo-import").set_input_files({
            "name": "historico.json", "mimeType": "application/json", "buffer": json.dumps(pacote).encode()
        })
        restaurado.wait_for_function("contarTentativas()===1")
        self.assertEqual(restaurado.evaluate("p=>aplicarImportacao(p)", pacote), 0)
        self.assertTrue(restaurado.evaluate("""() =>
          estudado('P02.sentido') && registroParte('P02.conectivos').proximo==='Caderno p. 5' &&
          contatos('port-12').length===1 && S.est['port-04'].contestada && S.est['port-04'].nota==='observação' &&
          Q('usr-meu-lote-001').unidade==='P02' && S.raw.taf.t01.valor===3 && diaHoje().itens[0].feito"""))
        restaurado.reload()
        restaurado.wait_for_function("contarTentativas()===1 && S.sync==='ok'")
        self.assertTrue(restaurado.evaluate("!!contatoPendente(Q('port-12'))"))


if __name__ == "__main__":
    unittest.main()
