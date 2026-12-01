/* global __dirname */
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const fonte = fs.readFileSync(
  path.resolve(__dirname, "../scripts/diagnosticar-notificacoes.js"),
  "utf8",
);
const segredo = "valor-sintetico-que-nao-pode-aparecer-no-relatorio";

function ambiente() {
  class XHR {
    constructor() {
      this.listeners = [];
      this.headers = {};
      this.status = 0;
    }
    open(method, url) {
      this.method = method;
      this.url = url;
    }
    setRequestHeader(nome, valor) {
      this.headers[nome] = valor;
    }
    send(body) {
      this.body = body;
    }
    addEventListener(_, fn) {
      this.listeners.push(fn);
    }
    getResponseHeader() {
      return this.tipo || "application/json";
    }
    terminar(status = 200, url = this.url) {
      this.status = status;
      this.responseURL = url;
      const listeners = this.listeners.splice(0);
      listeners.forEach((f) => f());
    }
  }
  const e = { chamadas: [], logs: [] };
  const w = {
    location: { href: "https://app.example.invalid/" },
    XMLHttpRequest: XHR,
  };
  w.fetch = async (...args) => {
    e.chamadas.push(args);
    if (e.falha) throw e.falha;
    return (
      e.resposta || {
        status: 200,
        url: "https://api.example.invalid/notificacoes/7/lida",
        headers: new Headers({ "Content-Type": "application/json" }),
      }
    );
  };
  e.originais = {
    open: XHR.prototype.open,
    send: XHR.prototype.send,
    fetch: w.fetch,
  };
  const contexto = {
    window: w,
    URL,
    Headers,
    Request,
    console: { info: (s) => e.logs.push(s) },
  };
  e.instalar = () => vm.runInNewContext(fonte, contexto);
  e.w = w;
  e.relatorio = () =>
    JSON.parse(JSON.stringify(w.ldoDiagnosticoNotificacoes.relatorio()));
  e.pedido = () => {
    const x = new XHR();
    x.open("PUT", "https://api.example.invalid/notificacoes/7/lida");
    return x;
  };
  e.instalar();
  return e;
}

test("instalar não faz requisições nem lê armazenamento", () => {
  const e = ambiente();
  assert.equal(e.chamadas.length, 0);
  assert.deepEqual(e.relatorio(), []);
});

test("XHR preserva corpo e registra presença do token sem guardá-lo", () => {
  const e = ambiente(),
    x = e.pedido();
  x.setRequestHeader("Authorization", "Bearer " + segredo);
  const corpo = { privado: segredo };
  x.send(corpo);
  x.terminar();
  const r = e.relatorio()[0];
  assert.equal(x.body, corpo);
  assert.equal(r.formato_bearer, true);
  assert.equal(r.status, 200);
  assert.equal(r.rota_pedido, "/notificacoes/:id/lida");
  assert.equal(
    JSON.stringify([e.relatorio(), e.logs]).includes(segredo),
    false,
  );
});

test("ausência e duplicação do cabeçalho são distinguíveis", () => {
  const e = ambiente(),
    sem = e.pedido();
  sem.send();
  sem.terminar(401);
  const duplicado = e.pedido();
  duplicado.setRequestHeader("Authorization", "Bearer " + segredo);
  duplicado.setRequestHeader("authorization", "Bearer " + segredo);
  duplicado.send();
  duplicado.terminar(401);
  assert.equal(e.relatorio()[0].autorizacao_presente, false);
  assert.equal(e.relatorio()[1].autorizacao_presente, true);
  assert.equal(e.relatorio()[1].formato_bearer, false);
});

test("não registra outras rotas nem query, fragmento ou ID da notificação", () => {
  const e = ambiente(),
    x = new e.w.XMLHttpRequest();
  x.open("POST", "/auth/login");
  x.send(segredo);
  x.terminar();
  const n = e.pedido();
  n.open(
    "GET",
    "https://api.example.invalid/notificacoes?segredo=" +
      segredo +
      "#" +
      segredo,
  );
  n.send();
  n.terminar();
  assert.equal(e.relatorio().length, 1);
  assert.equal(JSON.stringify(e.relatorio()).includes(segredo), false);
});

test("registra redirecionamento para outra origem e resposta HTML", () => {
  const e = ambiente(),
    x = e.pedido();
  x.tipo = "text/html; charset=utf-8";
  x.send();
  x.terminar(401, "https://outro.example.invalid/login?segredo=" + segredo);
  const r = e.relatorio()[0];
  assert.equal(r.destino_alterado, true);
  assert.equal(r.tipo_resposta, "html");
  assert.equal(r.rota_resposta, "outro_caminho");
  assert.equal(JSON.stringify(r).includes(segredo), false);
});

test("fetch usa Request e devolve a mesma resposta sem consumir o corpo", async () => {
  const e = ambiente();
  const pedido = new Request(
    "https://api.example.invalid/notificacoes/7/lida",
    {
      method: "PUT",
      headers: { Authorization: "Bearer " + segredo },
      body: "{}",
    },
  );
  e.resposta = {
    status: 200,
    url: pedido.url,
    headers: new Headers(),
    corpo: segredo,
  };
  assert.equal(await e.w.fetch(pedido), e.resposta);
  assert.equal(e.chamadas[0][0], pedido);
  assert.equal(e.relatorio()[0].formato_bearer, true);
  assert.equal(JSON.stringify(e.relatorio()).includes(segredo), false);
});

test("fetch preserva a exceção original e registra status zero", async () => {
  const e = ambiente();
  e.falha = new TypeError("falha sintética");
  await assert.rejects(e.w.fetch("/notificacoes"), (err) => err === e.falha);
  assert.equal(e.relatorio()[0].status, 0);
});

test("reinstalar não empilha interceptações e parar restaura os métodos", () => {
  const e = ambiente();
  e.instalar();
  const x = e.pedido();
  x.send();
  x.terminar();
  assert.equal(e.relatorio().length, 1);
  e.w.ldoDiagnosticoNotificacoes.parar();
  assert.equal(e.w.XMLHttpRequest.prototype.open, e.originais.open);
  assert.equal(e.w.XMLHttpRequest.prototype.send, e.originais.send);
  assert.equal(e.w.fetch, e.originais.fetch);
});
