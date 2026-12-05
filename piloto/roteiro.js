// Uma tentativa lógica por atividade, edição e rodada. Cada aparelho conserva a
// sua observação. A ordem usada para retomar é a mesma na leitura e no restauro.
const NOMES_ETAPAS = {A:'Entrada', B:'Aplicação', R:'Retomada', V:'Outra situação', P:'Recordação do princípio', T:'Parcela fixa da tarifa'};

function registrosGuia(unidade){
  return Object.values(S.raw.config).filter(d => d?.id?.startsWith?.('guia-') &&
    d.unidade === unidade && d.habilidade === GUIAS[unidade].habilidade && d.tentativa);
}
function ordemGuia(a,b){
  return a.em.localeCompare(b.em) || a.id.localeCompare(b.id);
}
function tentativasGuia(unidade){
  const tentativas = new Map();
  for (const d of registrosGuia(unidade)){
    if (d.versao !== GUIAS[unidade].versao || !Object.hasOwn(NOMES_ETAPAS,d.atividade)) continue;
    const t = tentativas.get(d.tentativa) || {ajustes:[], totalResultados:0};
    tentativas.set(d.tentativa,t);
    if (d.tipo==='ajuste'){t.ajustes.push(d);continue;}
    if (d.tipo==='resultado') t.totalResultados++;
    const atual = t[d.tipo];
    if (!atual || d.seq > atual.seq || (d.seq === atual.seq && ordemGuia(d,atual)>0)) t[d.tipo] = d;
  }
  for (const t of tentativas.values()){
    const r=t.resultado;
    if (r?.destino!=='conta') continue;
    // Uma cópia antiga sem vínculo só é inequívoca com uma única resposta.
    t.ajuste=t.ajustes.filter(a=>a.resultadoId ? a.resultadoId===r.id :
      t.totalResultados===1 && a.seq===r.seq+1).sort(ordemGuia).at(-1);
  }
  return [...tentativas.values()].filter(t=>t.ponto).sort((a,b)=>
    a.ponto.ordem-b.ponto.ordem || a.ponto.inicio.localeCompare(b.ponto.inicio) ||
    a.ponto.tentativa.localeCompare(b.ponto.tentativa));
}
function atividadeConhecida(unidade, atividade){
  return registrosGuia(unidade).some(d=>d.atividade===atividade && (d.tipo==='exposicao' || d.tipo==='resultado'));
}
function gravarGuia(p, tipo, campos={}){
  const seq=p.seq+1;
  const id=tipo==='ajuste'?`guia-ajuste-${p.id}-${S.meta.dev}`:`guia-${tipo}-${p.tentativa}-${S.meta.dev}-${seq}`;
  if (S.raw.config[id]) return S.raw.config[id];
  const doc={...p,...campos,id,tipo,seq,em:agoraISO()};
  enfileirar('config/'+id,{k:'set',d:doc});
  return doc;
}
function ultimoEstudoGuia(unidade){
  const estudos=tentativasGuia(unidade).map(t=>t.resultado).filter(r=>r?.diaEstudo);
  return estudos.sort((a,b)=>a.diaEstudo.localeCompare(b.diaEstudo)||ordemGuia(a,b)).at(-1);
}
function tarifaPendente(){
  let pendente=false;
  for (const t of tentativasGuia('M02')){
    const r=t.resultado, limite=r?.criterios?.limite;
    if (limite==='rever' || limite==='duvida') pendente=true;
    if (limite==='sim' && r.origem==='caderno' && r.ajuda==='nenhuma' && !r.conhecida) pendente=false;
  }
  return pendente;
}
function chamadaTarifa(){
  if (!tarifaPendente()) return '';
  const t=tentativasGuia('M02').at(-1);
  const conhecida=atividadeConhecida('M02','T') && (t.resultado || t.ponto.conhecida);
  const rotulo=conhecida?'Rever a tarifa no caderno':'Verificar a parcela fixa da tarifa';
  const botao=t.resultado || t.ponto.atividade==='T' ? botaoGuia('tarifa',rotulo,'M02') :
    'Conclua primeiro a atividade em andamento.';
  return `<div class="fund"><p>Parcela fixa da tarifa · a retomar.</p>
    ${conhecida?'<p>A situação do estacionamento já foi vista. Você pode refazê-la. O critério fica em aberto para um exemplo inédito.</p>':''}${botao}</div>`;
}
function passoSeguinteGuia(t){
  if (!t) return 'A';
  if (!t.resultado) return t.ponto.fase;
  const r=t.resultado;
  let destino=r.destino;
  if (t.ajuste){
    destino=t.ajuste.calculo==='ok' ? (r.ajuda==='nenhuma' && !r.conhecida?'seguir':'V') : 'reparo';
  }
  if (['reparo','B','V'].includes(destino) && !proximaVariante(r,destino)) return 'aberta';
  return destino;
}
function paradaAntigaGuia(){
  // Uma indicação de unidade legada pode ter uma nota mas nenhum recorte confirmado.
  return ROADMAP.unidades.map(u=>({u,r:registroUnidade(u.id)}))
    .filter(({u,r})=>r?.estagio==='em_estudo' && r.proximo && !partesUnidade(u.id).some(p=>registroParte(p.id)))
    .sort((a,b)=>(b.r.em||'').localeCompare(a.r.em||''))[0];
}
function retornoGuia(salvo){
  const proxima=continuarEstudo()?.parte;
  if (proxima && registroParte(proxima.id) && !estudado(proxima.id)) return proxima;
  const antiga=paradaAntigaGuia();
  if (antiga && !salvo) return proximaParte(antiga.u.id);
  return recortes.has(salvo) && !estudado(salvo) ? recortes.get(salvo) : proxima;
}
function temEstudoUnidade(id){
  return !!registroUnidade(id) || partesUnidade(id).some(p=>registroParte(p.id));
}
function navegacaoGuia(legado){
  const unidades=Object.keys(GUIAS);
  const sessoes=unidades.map(u=>tentativasGuia(u).at(-1)).filter(Boolean);
  const ultimas=sessoes.sort((a,b)=>(b.ajuste||b.resultado||b.ponto).em.localeCompare((a.ajuste||a.resultado||a.ponto).em) ||
    unidades.indexOf(a.ponto.unidade)-unidades.indexOf(b.ponto.unidade));
  const escolha=Object.values(S.raw.config).filter(d=>d?.id?.startsWith?.('modo-guias-')).sort(ordemGuia).at(-1);
  const antiga=paradaAntigaGuia();
  const nota=(legado && !estudado(legado.id) && registroParte(legado.id)) || antiga?.r;
  const parada=ultimas.find(t=>!t.resultado && t.ponto.fase!=='sem-fonte');
  const reparo=ultimas.find(t=>t.resultado && ['reparo','conta','B','V'].includes(passoSeguinteGuia(t)));
  const pendente=parada||reparo;
  const recente=ultimas[0]?.ponto;
  const foraDoPiloto=ORDEM_ESTUDO.slice(ORDEM_ESTUDO.indexOf('M02')+1).some(temEstudoUnidade);
  const entrada=legado?.unidade==='M01' || (temEstudoUnidade('P01') && temEstudoUnidade('P02'));
  const curto=escolha ? escolha.modo==='curto' : recente ? recente.percurso==='curto' :
    entrada && !foraDoPiloto && !unidadeCompleta('M02');
  let indicado=null;
  if (escolha?.modo!=='principal' && !(nota && (!recente || nota.em>(pendente?.ponto.em||recente.em)))){
    if (pendente) indicado={unidade:pendente.ponto.unidade,motivo:parada?'Retome o ponto salvo no caderno.':'Continue a partir da sua última conferência.'};
    else if (curto){
      const aguardaLei=sessoes.some(t=>!t.resultado && t.ponto.fase==='sem-fonte');
      const unidade=unidades.find(u=>!sessoes.some(t=>t.ponto.unidade===u) &&
        !(aguardaLei && GUIAS[u].atividades.A.artigos.length));
      if (unidade) indicado={unidade,motivo:aguardaLei?'O passo de consulta está salvo. Esta atividade pode ser feita só com o caderno.':GUIAS[unidade].motivo};
    }
  }
  const revisao=unidades.find(u=>{
    const t=sessoes.find(t=>t.ponto.unidade===u), ultimo=ultimoEstudoGuia(u);
    return t?.resultado && ['seguir','aberta'].includes(passoSeguinteGuia(t)) && ultimo && difDias(ultimo.diaEstudo,hoje())>=3;
  });
  return {indicado,revisao,antiga,retorno:retornoGuia(recente?.retorno || escolha?.retorno),curto,
    suspensa:ultimas.find(t=>!t.resultado && t.ponto.fase==='sem-fonte')?.ponto};
}
function botaoGuia(acao,texto,unidade,valor='',classe='btn btn-o'){
  return `<button type="button" class="${classe}" data-guia="${esc(acao)}" data-unidade="${esc(unidade)}" data-valor="${esc(valor)}">${esc(texto)}</button>`;
}
function chamadaGuia(nav){
  const {unidade,motivo}=nav.indicado;
  return `<p><b>${unidade} · ${esc(GUIAS[unidade].titulo)}</b></p><p>${esc(motivo)}</p>
    ${botaoGuia('abrir','Continuar no caderno',unidade,nav.curto?'curto':'manual','btn btn-n')}
    ${botaoGuia('principal','Seguir pela trilha principal',unidade,nav.retorno?.id||'','link')}`;
}
function iniciarAtividade(unidade,atividade,percurso,retorno,finalidade='estudo'){
  const g=GUIAS[unidade], anteriores=tentativasGuia(unidade);
  const ordem=anteriores.length+1, rodada=1+anteriores.filter(t=>t.ponto.atividade===atividade).length;
  const consulta=g.atividades[atividade].artigos.length>0;
  const memoria=unidade==='G01' && atividade!=='B';
  const ultimo=ultimoEstudoGuia(unidade);
  const p={unidade,habilidade:g.habilidade,versao:g.versao,atividade,rodada,ordem,
    tentativa:`${unidade}-${g.habilidade}-v${g.versao}-${atividade}-${rodada}`,seq:0,inicio:agoraISO(),
    percurso,retorno,finalidade,estudoAnterior:ultimo?.diaEstudo||null,consulta:consulta?'prevista':'sem consulta',
    conhecida:atividadeConhecida(unidade,atividade),ajuda:'nenhuma',fase:memoria?'memoria':'tarefa'};
  gravarGuia(p,'ponto');
}
function registrarModoGuia(modo,retorno){
  const id='modo-guias-'+S.meta.dev;
  const anterior=S.raw.config[id]?.em;
  const em=new Date(Math.max(Date.now(),anterior?Date.parse(anterior)+1:0)).toISOString();
  enfileirar('config/'+id,{k:'set',d:{id,em,modo,retorno}});
}
function abrirGuia(unidade,modo){
  const t=tentativasGuia(unidade).at(-1), retorno=retornoGuia(t?.ponto.retorno)?.id||'';
  registrarModoGuia(modo==='curto'?'curto':'guias',retorno);
  if (!t) iniciarAtividade(unidade,'A',modo,retorno);
  mostrarGuia(unidade);
}
function criteriosAtividade(p){
  return GUIAS[p.unidade].atividades[p.atividade].criterios || GUIAS[p.unidade].criterios;
}
function precisaDeCalculo(p){return ['M01','M02'].includes(p.unidade);}
function destinoResultado(p,origem,criterios,calculo,ajuda,memoria){
  if (p.atividade==='P') return memoria==='preservada' && p.memoriaAntes==='anotada' && ajuda==='nenhuma'?'seguir':'aberta';
  if (origem==='exemplo' || (origem!=='caderno' && p.atividade==='A')) return 'B';
  const dificuldade=Object.values(criterios).some(v=>v!=='sim');
  const independente=origem==='caderno' && !p.conhecida && ajuda==='nenhuma';
  if (p.atividade==='T' && (!independente || dificuldade)) return 'aberta';
  if (p.atividade==='A') return dificuldade||calculo==='rever'?'reparo':'B';
  if (dificuldade) return p.atividade==='V'||atividadeConhecida(p.unidade,'V')?'aberta':'reparo';
  if (calculo==='rever') return 'conta';
  if (p.finalidade==='pratica conhecida' && origem==='caderno') return 'seguir';
  if (!independente) return atividadeConhecida(p.unidade,'V')||p.atividade==='V'?'aberta':'V';
  return 'seguir';
}
function salvarResultado(p,origem,criterios={},calculo='',ajuda=p.ajuda,memoria=''){
  const diaEstudo=origem==='vista'?null:(p.diaTarefa||hoje());
  const intervalo=p.estudoAnterior && diaEstudo ? difDias(p.estudoAnterior,diaEstudo) : null;
  const independente=origem==='caderno' && !p.conhecida && ajuda==='nenhuma';
  const parcial=Object.values(criterios).includes('sim') || (p.atividade==='P' && memoria==='preservada' && p.memoriaAntes==='anotada');
  const evidencia=independente && !parcial?'dificuldade relatada':independente ? (p.finalidade==='retomada' && intervalo>0?'recuperação observada':
    p.finalidade==='retomada'?'prática imediata':p.atividade==='A'?'observado na entrada':'aplicação provisória') :
    origem==='papel'?'autoconferido':origem==='vista'?'exposição declarada':'prática com apoio ou conhecida';
  gravarGuia(p,'resultado',{origem,criterios,calculo,ajuda,memoria,diaEstudo,intervalo,evidencia,
    destino:destinoResultado(p,origem,criterios,calculo,ajuda,memoria)});
}
function materialGuia(p){
  const g=GUIAS[p.unidade], arts=g.atividades[p.atividade].artigos;
  const links=g.fontes.map(([nome,url])=>`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(nome)}</a>`).join('');
  const lei=S.c.leis['lei-13022'];
  const local=arts.length && arts.every(n=>lei?.artigos.some(a=>a.art===String(n)));
  return `<details class="fund"><summary>${arts.length?'Consultar a lei · arts. '+arts.join(', '):'Material opcional da OBMEP'}</summary>
    <div class="stack">${links}</div>${arts.length?'<p class="small">Você também pode usar o PDF oficial salvo no aparelho.</p>':''}
    ${local?`<details><summary>Ler na Lei seca deste aparelho</summary>${arts.map(n=>`<h4>Art. ${n}</h4>${htmlArtigo(lei,n)}`).join('')}</details>`:''}</details>`;
}
const DICAS_GUIA={
  M01:'Separe o total inicial, o que saiu e o que ainda está disponível. Faça um desenho para comparar as frações.',
  M02:'Escreva primeiro o que permanece fixo em cada situação. Compare sua previsão com o resultado da conta.',
  J00:{A:'Compare o inciso IV e o parágrafo único.',B:'Compare o caput e o § 1º.',R:'Compare o caput e o parágrafo único.',V:'Compare o caput e o parágrafo único.'},
  G01:'Leia as aberturas dos arts. 2º a 5º antes de escolher a categoria.'
};
function pistaGuia(p){
  if (p.atividade==='T') return 'Separe a taxa de entrada do valor cobrado pelas horas de estacionamento.';
  const dica=DICAS_GUIA[p.unidade];
  return typeof dica==='string'?dica:dica[p.atividade];
}
function botoesExposicao(p){
  return `<details class="fund"><summary>Já fiz ou vi esta atividade</summary>
    ${botaoGuia('vista','Já vi a solução',p.unidade)}${botaoGuia('papel','Fiz e conferi no papel',p.unidade)}</details>`;
}
function telaTarefaGuia(p){
  const g=GUIAS[p.unidade], a=g.atividades[p.atividade], b=(acao,txt,valor='',classe)=>botaoGuia(acao,txt,p.unidade,valor,classe);
  if (p.fase==='memoria') return `<p><b>Primeiro, com a lei fechada</b></p><p>${esc(a.perguntas[0])}</p>
    ${b('memoria','Anotei o que lembrei','anotada','btn btn-n')}${b('memoria','Não lembrei desta vez','ausente')}${b('memoria','Precisei consultar para lembrar','assistida')}${botoesExposicao(p)}`;
  if (p.fase==='sem-fonte') return `<h3>Consulta pendente</h3><p>Seu ponto está salvo. Use uma cópia oficial, a Lei seca do aparelho ou siga para outra atividade.</p>
    ${materialGuia(p)}${b('fonte','Tenho a fonte · continuar')}${b('alternar','Estudar outra matéria')}`;
  if (p.fase==='pronta') return `<p>Resposta registrada no caderno. Você pode pausar aqui ou abrir a conferência desta atividade.</p>${b('conferir','Conferir minha resposta','','btn btn-n')}`;
  if (p.fase==='exemplo') return `<h3>Exemplo para estudar</h3><p>${esc(g.exemplo)}</p>${materialGuia(p)}${b('fim-exemplo','Fechei o exemplo · seguir para a aplicação','','btn btn-n')}`;
  const perguntas=p.memoriaAntes?a.perguntas.slice(1):a.perguntas;
  return `<p class="small muted">${a.artigos.length?'Use a lei aberta para esta consulta.':'Use caderno e lápis. Mostre o raciocínio antes de conferir.'}
    ${p.unidade==='M02' && p.atividade!=='T'?'Considere equipes e máquinas de mesmo rendimento, sem esperas. Faça uma previsão antes de calcular.':''}
    ${p.finalidade==='pratica conhecida'?'Você já viu esta atividade. A próxima situação inédita fica guardada para outro dia.':''}
    ${p.finalidade==='variantes esgotadas'?'As duas situações de retomada já foram vistas. Você pode refazer esta no caderno.':''}</p>
    ${perguntas.map(q=>`<p>${esc(q)}</p>`).join('')}
    ${p.atividade==='A'?'<p class="small muted">Com dez minutos, faça a entrada e sua conferência. A aplicação pode ficar para depois.</p>':''}
    ${a.artigos.length?materialGuia(p):''}
    ${b('pronta','Terminei no caderno','','btn btn-n')}
    ${p.atividade==='P'?'':p.ajuda==='pista'?`<p class="fund">${esc(pistaGuia(p))}</p>`:b('pista','Preciso de uma pista')}
    ${p.atividade==='A'?b('exemplo','Prefiro estudar um exemplo'):''}
    ${a.artigos.length?b('sem-fonte','Estou sem a fonte'):''}${botoesExposicao(p)}`;
}
function seletorGuia(nome,rotulo,opcoes){
  return `<label class="stack small">${esc(rotulo)}<select class="sel" required name="${esc(nome)}"><option value="">Escolha</option>
    ${opcoes.map(([v,label])=>`<option value="${esc(v)}">${esc(label)}</option>`).join('')}</select></label>`;
}
function telaCorrecaoGuia(p){
  const a=GUIAS[p.unidade].atividades[p.atividade];
  const rubrica=criteriosAtividade(p);
  const criterios=p.unidade==='J00'?seletorGuia('endereco',rubrica.endereco,
    [['sim','Sim, indiquei a subdivisão'],['rever','Preciso rever o endereço'],['duvida','Ainda tenho dúvida']])+
    seletorGuia('regra','Identifiquei quem age e o sentido do verbo',
      [['sim','Sim, justifiquei os dois'],['verbo','Preciso rever o verbo'],['sujeito','Preciso rever quem age'],
       ['rever','Preciso rever os dois'],['duvida','Ainda tenho dúvida']]):Object.entries(rubrica).map(([k,rotulo])=>
    seletorGuia(k,rotulo,[['sim','Sim, justifiquei no caderno'],['rever','Preciso rever'],['duvida','Ainda tenho dúvida']])).join('');
  const memoria=p.memoriaAntes && p.memoriaAntes!=='ausente'?seletorGuia('memoria','Antes de abrir a lei, lembrei o princípio',
    [['preservada','Com sentido preservado'],['parcial','Em parte'],['ausente','Não consegui recuperar']]):'';
  return `<h3>Confira sua resposta</h3><p class="fund">${esc(a.correcao)}</p>
    <form class="stack" data-conferencia-guia>${memoria}${criterios}
    ${precisaDeCalculo(p)?seletorGuia('calculo','A operação numérica ficou correta?',[['sim','Sim'],['rever','Quero conferir a conta']]):''}
    ${p.ajuda==='pista'?'<p class="small">Pista adicional registrada.</p>':`<label class="stack small">Condição da tentativa<select class="sel" name="ajuda"><option value="nenhuma">${p.consulta==='prevista'?'Consultei a lei por conta própria':'Fiz sem ajuda'}</option><option value="pista">Recebi ajuda adicional</option><option value="solucao">Já conhecia a solução</option><option value="desconhecida">Não sei informar</option></select></label>`}
    <button class="btn btn-n" type="submit">Registrar conferência</button></form>`;
}
function proximaVariante(r,destino){
  const usarB=destino==='B' || (destino==='reparo' && r.atividade==='A');
  return (usarB?['B','V']:['V']).find(k=>!atividadeConhecida(r.unidade,k));
}
function treinoDoGuia(unidade){
  return (GUIAS[unidade].questoes||[]).map(([id,rv])=>{
    const q=Q(id);
    return (q?.revisao||1)===rv && preparadaParaPratica(q) &&
      requisitosQuestao(q).some(id=>GUIAS[unidade].partes.includes(id))?q:null;
  }).filter(Boolean);
}
function observacoesGuia(r,ajuste){
  const criterios=Object.entries(r.criterios).map(([key,v])=>
    `<li>${esc(criteriosAtividade(r)[key])} · ${v==='sim'?esc(r.evidencia):v==='duvida'?'ainda tenho dúvida':'a retomar'}</li>`).join('');
  return `${criterios?`<ul>${criterios}</ul>`:''}
    ${r.memoria?`<p>${r.memoriaAntes==='assistida'?'Lembrança com consulta':'Recordação com a lei fechada'} · ${esc(r.memoria)}.</p>`:''}
    ${r.calculo?`<p>Cálculo · ${ajuste?.calculo==='ok'?'corrigido na conferência':r.calculo==='sim'?'conferido':'rever a operação'}.</p>`:''}
    ${r.consulta==='prevista'?'<p>Consulta à lei prevista na atividade.</p>':''}
    ${r.intervalo!==null && r.finalidade!=='estudo'?`<p>${r.intervalo===0?'Prática imediata · mesmo dia do último estudo':plural(r.intervalo,'dia','dias')+' desde o último estudo registrado'}.</p>`:''}`;
}
function motivoReparo(r){
  const criterio=Object.keys(r.criterios).find(k=>r.criterios[k]!=='sim') || (r.calculo==='rever'?'calculo':'');
  return GUIAS[r.unidade].atividades[r.atividade].reparos?.[criterio] || '';
}
function memoriaAnteriorGuia(){
  const anterior=tentativasGuia('G01').map(t=>t.resultado).filter(r=>r?.memoria).at(-1);
  if (!anterior) return '';
  const recado=anterior.memoria==='preservada'?'':' Retome o princípio com a lei fechada antes da próxima consulta.';
  return `<p>Última recordação do princípio · ${esc(anterior.memoria)}${anterior.memoriaAntes==='assistida'?' (com consulta)':''}.${recado}</p>`;
}
function retomarSomentePrincipio(r){
  if (r.unidade!=='G01' || (r.memoria==='preservada' && r.memoriaAntes==='anotada')) return false;
  return r.atividade==='P' || (['R','V'].includes(r.atividade) && r.origem==='caderno' &&
    r.ajuda==='nenhuma' && r.criterios.dispositivo==='sim' && r.criterios.categoria==='sim');
}
function telaResultadoGuia(t){
  const r=t.resultado, unidade=r.unidade, g=GUIAS[unidade];
  const b=(acao,txt,valor='',classe)=>botaoGuia(acao,txt,unidade,valor,classe);
  const destino=passoSeguinteGuia(t);
  let texto='',acao='';
  if (destino==='conta'){
    texto='O modelo foi justificado. Refaça somente a operação do caderno e compare com a conferência.';
    acao=b('conta','Conferi e corrigi a conta','ok','btn btn-n')+b('conta','A dúvida continua','duvida');
  } else if (['reparo','B','V'].includes(destino)){
    const prox=proximaVariante(r,destino);
    texto=destino==='reparo'?motivoReparo(r):destino==='B'?'Agora aplique a ideia em outra situação com o exemplo fechado.':'Use uma situação diferente para conferir a justificativa.';
    if (prox) acao=b('avancar',prox==='B'?'Fazer a aplicação':'Tentar outra situação',prox,'btn btn-n');
    else texto+=' As variantes disponíveis já foram usadas. A habilidade fica em aberto.';
  } else {
    texto=destino==='aberta'?'Habilidade em aberto. Guarde a explicação para o reencontro.':'Estudo registrado. A próxima retomada pode ser feita em outra data.';
    if (t.ajuste?.calculo==='ok') texto+=' A operação foi reconferida com a solução disponível.';
    else if (destino==='aberta' && motivoReparo(r)) texto+=' '+motivoReparo(r);
  }
  if (!acao) acao=b('seguir','Ver próximo passo no roteiro','','btn btn-n');
  if (destino==='aberta') acao+=b('alternar','Estudar outra matéria');
  const detalhe=g.atividades[r.atividade];
  return `<h3>${r.origem==='papel'?'Estudo autoconferido':r.origem==='vista'?'Exposição registrada':'Registro do caderno'}</h3>
    ${observacoesGuia(r,t.ajuste)}${unidade==='G01' && !r.memoria?memoriaAnteriorGuia():''}<p>${esc(texto)}</p>${destino==='reparo'?materialGuia(r):''}${acao}
    ${unidade==='M02'?chamadaTarifa():''}
    ${t.exposicao?`<details class="fund" ${t.exposicao.aposResultado?'open':''}><summary>Reabrir explicação desta atividade</summary>
      <p>${esc(detalhe.correcao)}</p>${(detalhe.decisao||[]).map(s=>`<p>${esc(s)}</p>`).join('')} ${materialGuia(r)}</details>`:b('explicacao','Consultar explicação desta atividade')}
    ${['seguir','aberta'].includes(destino)?b('retomar',retomarSomentePrincipio(r)?'Retomar só a lembrança do princípio':'Voltar a praticar esta habilidade'):''}
    ${treinoDoGuia(unidade).length?b('praticar','Praticar questões compatíveis'):''}
    <p class="small muted">${esc(g.limite)}</p>`;
}
function mostrarGuia(unidade){
  const t=tentativasGuia(unidade).at(-1); if (!t) return;
  const p=t.ponto, r=t.resultado, guia=GUIAS[unidade];
  const etapa=NOMES_ETAPAS[p.atividade], conhecida=p.conhecida?' · prática conhecida':'';
  const conteudo=r?telaResultadoGuia(t):t.exposicao?telaCorrecaoGuia(p):telaTarefaGuia(p);
  render();
  abrirSheet(`<section class="sec guia" data-guia-tentativa="${esc(p.tentativa)}" data-etag="${esc(marcaGuia(t))}">
    <div class="row"><span class="label">${unidade} · Caderno</span><button class="btn btn-s btn-sm" data-act="fechar-sheet">Pausar e fechar</button></div>
    <h2>${esc(guia.titulo)}</h2><p class="chip">${etapa}${conhecida}</p>${conteudo}</section>`,guia.titulo);
}
function marcaGuia(t){ return [t.ponto.id,t.exposicao?.id,t.resultado?.id,t.ajuste?.id,t.ponto.unidade==='M02' && tarifaPendente()].join('/'); }
function atualizarGuiaAberto(){
  const tela=document.querySelector('#sheet [data-guia-tentativa]');
  if (tela) conferirTelaGuia(tela);
}
function outraMateria(p){
  const proxima=Object.keys(GUIAS).find(u=>u!==p.unidade && !tentativasGuia(u).length &&
    !(p.fase==='sem-fonte' && GUIAS[u].atividades.A.artigos.length));
  if (proxima) abrirGuia(proxima,p.percurso);
  else {
    const id=ORDEM_ESTUDO.find(id=>id!==p.unidade && !unidadeCompleta(id) &&
      (p.fase!=='sem-fonte' || /^[PM]/.test(id)));
    const parte=id?proximaParte(id):retornoGuia(p.retorno);
    fecharSheet();ir('roteiro');if (parte) abrirUnidade(parte.unidade,parte.id);
  }
}
function abrirPrincipal(retorno){
  registrarModoGuia('principal',retorno);
  fecharSheet();ir('roteiro');
  const p=retornoGuia(retorno);
  if (p) abrirUnidade(p.unidade,p.id);
}
function retomarGuia(unidade,tarifa=false){
  const ultima=tentativasGuia(unidade).at(-1);
  if (!ultima){ abrirGuia(unidade,'manual');return; }
  if (!ultima.resultado){ mostrarGuia(unidade);return; }
  const ineditas=['R','V'].filter(k=>!atividadeConhecida(unidade,k));
  let etapa=ineditas[0] || 'R', finalidade='retomada';
  if (tarifa) etapa='T';
  else if (retomarSomentePrincipio(ultima.resultado)) etapa='P';
  else if (!ineditas.length) finalidade='variantes esgotadas';
  else if (ineditas.length===1 && ultimoEstudoGuia(unidade)?.diaEstudo===hoje() && passoSeguinteGuia(ultima)==='seguir'){
    etapa=ineditas[0]==='V'?'R':'V';
    finalidade='pratica conhecida';
  }
  const nav=navegacaoGuia(continuarEstudo()?.parte);
  const modo=nav.curto?'curto':'manual', retorno=nav.retorno?.id||'';
  registrarModoGuia(modo,retorno);
  iniciarAtividade(unidade,etapa,modo,retorno,finalidade);
  mostrarGuia(unidade);
}
function conferirTelaGuia(el){
  const tela=el.closest('[data-guia-tentativa]');
  if (!tela) return null;
  const unidade=tela.dataset.guiaTentativa.split('-')[0];
  const t=tentativasGuia(unidade).at(-1);
  if (!t || tela.dataset.etag!==marcaGuia(t)){
    if (t) mostrarGuia(unidade); else fecharSheet();
    return null;
  }
  return t;
}
document.addEventListener('click',ev=>{
  const el=ev.target.closest('[data-guia]');
  if (!el || !CLOUD.uid) return;
  const {guia:acao,unidade,valor}=el.dataset;
  if (!Object.hasOwn(GUIAS,unidade)) return;
  if (acao==='abrir'){ abrirGuia(unidade,valor||'manual');return; }
  if (acao==='sequencia'){ abrirGuia(unidade,'curto');return; }
  if (acao==='principal'){ abrirPrincipal(valor);return; }
  if (acao==='retomar'){ retomarGuia(unidade);return; }
  if (acao==='tarifa'){ if (unidade==='M02' && tarifaPendente()) retomarGuia(unidade,true);return; }
  const t=conferirTelaGuia(el); if (!t) return;
  const p=t.ponto;
  switch(acao){
    case 'memoria': gravarGuia(p,'ponto',{fase:'tarefa',memoriaAntes:valor,diaMemoria:hoje()});break;
    case 'pista': gravarGuia(p,'ponto',{ajuda:'pista'});break;
    case 'exemplo': gravarGuia(p,'ponto',{fase:'exemplo',ajuda:'exemplo'});break;
    case 'fim-exemplo': salvarResultado(p,'exemplo');break;
    case 'sem-fonte': gravarGuia(p,'ponto',{fase:'sem-fonte'});break;
    case 'fonte': gravarGuia(p,'ponto',{fase:'tarefa'});break;
    case 'alternar': outraMateria(p);return;
    case 'pronta': gravarGuia(p,'ponto',{fase:'pronta',diaTarefa:hoje()});break;
    case 'explicacao': gravarGuia(t.resultado,'exposicao',{solucaoVista:true,aposResultado:true});break;
    case 'conferir': gravarGuia(p,'exposicao',{solucaoVista:true});break;
    case 'vista': case 'papel':
      gravarGuia(p,'exposicao',{solucaoVista:true,declarada:true});
      salvarResultado(p,acao,{},'',acao==='papel'?'autoconferido':'solucao');break;
    case 'conta': gravarGuia(t.resultado,'ajuste',{resultadoId:t.resultado.id,calculo:valor});break;
    case 'avancar': iniciarAtividade(unidade,valor,p.percurso,p.retorno,p.finalidade==='estudo'?'estudo':'retomada');break;
    case 'seguir':
      fecharSheet();ir('roteiro');return;
    case 'praticar': {
      const ids=idsTreino(treinoDoGuia(unidade));
      if (ids.length){fecharSheet();abrirSessao({modo:'treino',titulo:GUIAS[unidade].titulo,ids});}
      return;
    }
    default:return;
  }
  mostrarGuia(unidade);
});
document.addEventListener('submit',ev=>{
  if (!ev.target.matches('[data-conferencia-guia]')) return;
  ev.preventDefault();
  const t=conferirTelaGuia(ev.target); if (!t || t.resultado || !t.exposicao) return;
  const p=t.ponto, campos=new FormData(ev.target);
  const criterios=Object.fromEntries(Object.keys(criteriosAtividade(p)).map(k=>[k,campos.get(k)]));
  if (p.unidade==='J00'){
    const regra=campos.get('regra');
    for (const k of ['verbo','sujeito']){
      criterios[k]=['verbo','sujeito'].includes(regra)?(regra===k?'rever':'sim'):regra;
    }
  }
  salvarResultado(p,'caderno',criterios,campos.get('calculo')||'',campos.get('ajuda')||p.ajuda,
    campos.get('memoria')||p.memoriaAntes||'');
  mostrarGuia(p.unidade);
});
