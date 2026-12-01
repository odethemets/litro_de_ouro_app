// Cole no Console da página publicada. Não lê armazenamento nem faz requisições.
(() => {
  "use strict";
  const w = window;
  w.ldoDiagnosticoNotificacoes?.parar();
  const registros = [];
  const estados = new WeakMap();
  const proto = w.XMLHttpRequest.prototype;
  const original = {
    open: proto.open,
    setRequestHeader: proto.setRequestHeader,
    send: proto.send,
    fetch: w.fetch,
  };

  function destino(valor) {
    try {
      const u = new URL(String(valor), w.location.href);
      const rota = /\/notificacoes(?:\/(\d+)\/lida)?\/?$/.exec(u.pathname);
      return {
        origem: u.origin,
        rota: rota
          ? rota[1]
            ? "/notificacoes/:id/lida"
            : "/notificacoes"
          : "outro_caminho",
      };
    } catch {
      return { origem: "desconhecida", rota: "outro_caminho" };
    }
  }

  function cabecalho(valor) {
    return {
      autorizacao_presente: typeof valor === "string" && valor.length > 0,
      formato_bearer:
        typeof valor === "string" && /^Bearer\s+[^\s,]+$/i.test(valor.trim()),
    };
  }

  function iniciar(metodo, alvo, auth, transporte) {
    const linha = {
      metodo: String(metodo).toUpperCase(),
      transporte,
      origem_pedido: alvo.origem,
      rota_pedido: alvo.rota,
      autorizacao_presente: auth.autorizacao_presente,
      formato_bearer: auth.formato_bearer,
      concluido: false,
      status: null,
      tipo_resposta: "nao_informado",
      origem_resposta: "desconhecida",
      rota_resposta: "outro_caminho",
      destino_alterado: null,
    };
    registros.push(linha);
    if (registros.length > 20) registros.shift();
    return linha;
  }

  function concluir(linha, status, endereco, tipo) {
    const alvo = destino(endereco);
    linha.concluido = true;
    linha.status =
      Number.isInteger(status) && status >= 0 && status <= 599 ? status : 0;
    linha.tipo_resposta = /^application\/json\b/i.test(tipo || "")
      ? "json"
      : /^text\/html\b/i.test(tipo || "")
        ? "html"
        : "outro";
    linha.origem_resposta = alvo.origem;
    linha.rota_resposta = alvo.rota;
    linha.destino_alterado = !endereco
      ? null
      : alvo.origem !== linha.origem_pedido || alvo.rota !== linha.rota_pedido;
  }

  function abrir(metodo, endereco) {
    const resultado = original.open.apply(this, arguments);
    const alvo = destino(endereco);
    estados.set(this, { metodo, alvo, auth: cabecalho(null), authContagem: 0 });
    return resultado;
  }

  function definirCabecalho(nome, valor) {
    const resultado = original.setRequestHeader.apply(this, arguments);
    const estado = estados.get(this);
    if (estado && String(nome).toLowerCase() === "authorization") {
      estado.authContagem++;
      estado.auth = cabecalho(valor);
      if (estado.authContagem > 1) estado.auth.formato_bearer = false;
    }
    return resultado;
  }

  function enviar() {
    const estado = estados.get(this);
    if (!estado || estado.alvo.rota === "outro_caminho") {
      return original.send.apply(this, arguments);
    }
    const linha = iniciar(estado.metodo, estado.alvo, estado.auth, "xhr");
    this.addEventListener(
      "loadend",
      () => {
        concluir(
          linha,
          this.status,
          this.responseURL,
          this.getResponseHeader("Content-Type"),
        );
      },
      { once: true },
    );
    return original.send.apply(this, arguments);
  }

  async function buscar(entrada, opcoes) {
    const pedido =
      typeof Request !== "undefined" && entrada instanceof Request
        ? entrada
        : null;
    const alvo = destino(pedido ? pedido.url : entrada);
    if (alvo.rota === "outro_caminho") {
      return original.fetch.apply(this, arguments);
    }
    const headers = new Headers(opcoes?.headers ?? pedido?.headers);
    const linha = iniciar(
      opcoes?.method ?? pedido?.method ?? "GET",
      alvo,
      cabecalho(headers.get("Authorization")),
      "fetch",
    );
    try {
      const resposta = await original.fetch.apply(this, arguments);
      concluir(
        linha,
        resposta.status,
        resposta.url,
        resposta.headers.get("Content-Type"),
      );
      return resposta;
    } catch (erro) {
      concluir(linha, 0, "", "");
      throw erro;
    }
  }

  proto.open = abrir;
  proto.setRequestHeader = definirCabecalho;
  proto.send = enviar;
  if (typeof original.fetch === "function") w.fetch = buscar;
  w.ldoDiagnosticoNotificacoes = {
    relatorio: () => registros.map((r) => ({ ...r })),
    parar() {
      if (proto.open === abrir) proto.open = original.open;
      if (proto.setRequestHeader === definirCabecalho)
        proto.setRequestHeader = original.setRequestHeader;
      if (proto.send === enviar) proto.send = original.send;
      if (w.fetch === buscar) w.fetch = original.fetch;
    },
  };
  console.info(
    "Diagnóstico ativo. Atualize a central e tente marcar um aviso. Depois execute: JSON.stringify(window.ldoDiagnosticoNotificacoes.relatorio(), null, 2)",
  );
})();
