/* global __dirname */
// Axios e fontes reais; hooks, navegação e transporte HTTP simulados.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");
const axios = require("axios");

const turno = () => new Promise((resolve) => setImmediate(resolve));
function pendente() {
  let resolve;
  const promise = new Promise((r) => {
    resolve = r;
  });
  return { promise, resolve };
}
function todos(no, tipo) {
  if (Array.isArray(no)) return no.flatMap((n) => todos(n, tipo));
  if (!no || typeof no !== "object") return [];
  return [
    ...(no.type === tipo ? [no] : []),
    ...todos(no.props?.children, tipo),
  ];
}

function normalizarCaminho(caminho) {
  return caminho.split("\\").join("/");
}

function ambiente(simularWindows = true) {
  const e = {
    token: "sessao-sintetica",
    chamadas: [],
    rejeitados: [],
    recargas: 0,
    login: [],
  };
  e.auth = {
    token: e.token,
    userToken: e.token,
    status: "AUTHENTICATED",
    openAuth: (t) => e.login.push(t),
  };
  e.trocarToken = (token) => {
    e.token = token;
    e.auth.token = token;
    e.auth.userToken = token;
    e.auth.status = token ? "AUTHENTICATED" : "GUEST";
  };
  e.consulta = {
    loading: false,
    erro: false,
    atualizar: () => e.recargas++,
    dados: {
      nao_lidas: 1,
      itens: [
        {
          id: 7,
          posto_id: 11,
          posto_nome: "Posto sintético",
          combustivel_codigo: "etanol",
          preco_anterior: 4.5,
          preco_novo: 4.2,
          criado_em: "2026-12-01T03:57:11Z",
          lida: false,
        },
      ],
    },
  };
  let dono;
  const hooks = {
    useState(inicial) {
      const d = dono,
        i = d.i++;
      if (!(i in d.slots))
        d.slots[i] = typeof inicial === "function" ? inicial() : inicial;
      return [
        d.slots[i],
        (v) => {
          if (!d.montado) d.aposSaida++;
          d.slots[i] = typeof v === "function" ? v(d.slots[i]) : v;
        },
      ];
    },
    useRef(inicial) {
      const d = dono,
        i = d.i++;
      if (!(i in d.slots)) d.slots[i] = { current: inicial };
      return d.slots[i];
    },
    useEffect(fn, deps) {
      const d = dono,
        i = d.i++,
        antigo = d.slots[i];
      if (!antigo || deps.some((v, j) => !Object.is(v, antigo.deps[j]))) {
        d.effects.push(() => {
          antigo?.cleanup?.();
          d.slots[i] = { deps, cleanup: fn() };
        });
      }
    },
  };
  const cache = new Map();
  const clientes = [];
  const axiosIsolado = {
    ...axios,
    create(config) {
      const cliente = axios.create(config);
      cliente.defaults.adapter = async (pedido) => {
        e.chamadas.push(pedido);
        return e.resposta(pedido);
      };
      clientes.push(cliente);
      return cliente;
    },
  };
  const jsx = (type, props, key) => ({ type, props: props || {}, key });
  function carregar(rel) {
    rel = normalizarCaminho(rel);
    if (cache.has(rel)) return cache.get(rel);
    const arquivo = path.resolve(__dirname, "../src", rel);
    let fonte = fs.readFileSync(arquivo, "utf8");
    if (rel === "screens/Notificacoes/index.tsx")
      fonte += "\nexport { ConteudoNotificacoes };";
    const js = ts.transpileModule(fonte, {
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        target: ts.ScriptTarget.ES2022,
        jsx: ts.JsxEmit.ReactJSX,
      },
    }).outputText;
    const module = { exports: {} };
    vm.runInNewContext(js, {
      module,
      exports: module.exports,
      Error,
      Date,
      Number,
      Set,
      URL,
      AbortController,
      require(nome) {
        if (nome === "axios") return axiosIsolado;
        if (nome === "react") return hooks;
        if (nome === "react/jsx-runtime") return { jsx, jsxs: jsx };
        if (nome === "react-native")
          return { Text: "Text", Pressable: "Pressable" };
        if (nome.endsWith("/design") && !nome.endsWith("/theme/design"))
          return {
            ...Object.fromEntries(
              ["AppButton", "Notice", "Page", "Surface", "AppField"].map(
                (n) => [n, n],
              ),
            ),
            useAppTheme: () => ({ colors: {} }),
          };
        if (nome.endsWith("/AuthContext")) return { useAuth: () => e.auth };
        if (nome.endsWith("/useConsultaConta"))
          return { useConsultaConta: () => e.consulta };
        const destino = path.resolve(path.dirname(arquivo), nome);
        const identificador = normalizarCaminho(
          simularWindows ? path.win32.normalize(destino) : destino,
        );
        if (identificador.endsWith("/services/configuracao"))
          return { API_URL: "https://api.example.invalid" };
        if (identificador.endsWith("/services/sessao"))
          return {
            lerTokenAtivo: () => e.token,
            rejeitarToken: (token) => {
              e.rejeitados.push(token);
              if (e.token === token) e.trocarToken(null);
            },
          };
        const ext = [".ts", ".tsx"].find((s) => fs.existsSync(destino + s));
        if (!ext) throw new Error("Import não simulado: " + nome);
        const relativo = path.relative(
          path.resolve(__dirname, "../src"),
          destino + ext,
        );
        return carregar(
          simularWindows ? path.win32.normalize(relativo) : relativo,
        );
      },
    });
    cache.set(rel, module.exports);
    return module.exports;
  }
  e.api = carregar("services/API.ts").api;
  e.resposta = async (config) => ({
    config,
    status: 200,
    statusText: "OK",
    headers: {},
    data: { lida: true },
  });
  e.servico = carregar("services/alertas.ts");
  assert.equal(
    clientes.length,
    1,
    "Os imports devem compartilhar o mesmo cliente API.",
  );
  e.tela = () => carregar("screens/Notificacoes/index.tsx");
  e.montar = () => {
    const fn = e.tela().ConteudoNotificacoes;
    const d = { slots: [], i: 0, effects: [], montado: true, aposSaida: 0 };
    d.render = () => {
      d.i = 0;
      d.effects = [];
      dono = d;
      try {
        d.arvore = fn({ navigation: { navigate() {} } });
      } finally {
        dono = null;
      }
      d.effects.forEach((f) => f());
    };
    d.sair = () => {
      d.montado = false;
      d.slots.forEach((s) => s?.cleanup?.());
    };
    d.botao = () =>
      todos(d.arvore, "AppButton").find((b) =>
        b.props.label.startsWith("Marcar aviso"),
      );
    d.render();
    return d;
  };
  return e;
}

test("caminhos POSIX também preservam os mocks e o cliente API compartilhado", async () => {
  const e = ambiente(false);
  await e.servico.marcarAvisoLido(7, new AbortController().signal);
  assert.equal(e.chamadas.length, 1);
  assert.equal(
    e.chamadas[0].headers.get("Authorization"),
    "Bearer sessao-sintetica",
  );
});

test("envia PUT autenticado com corpo e sinal corretos", async () => {
  const e = ambiente(),
    signal = new AbortController().signal;
  await e.servico.marcarAvisoLido(7, signal);
  assert.equal(e.chamadas.length, 1);
  const c = e.chamadas[0];
  assert.equal(c.method, "put");
  assert.equal(c.url, "/notificacoes/7/lida");
  assert.equal(c.headers.get("Authorization"), "Bearer sessao-sintetica");
  assert.equal(c.data, "{}");
  assert.equal(c.signal, signal);
});

test("sem sessão ou com ID inválido não chama a API", async () => {
  const e = ambiente(),
    signal = new AbortController().signal;
  for (const id of [0, -1, 1.2, "7", true, NaN]) {
    await assert.rejects(e.servico.marcarAvisoLido(id, signal));
  }
  e.trocarToken(null);
  await assert.rejects(e.servico.marcarAvisoLido(7, signal));
  assert.equal(e.chamadas.length, 0);
});

test("cancelamento anterior ao envio não chama a API", async () => {
  const e = ambiente(),
    controller = new AbortController();
  controller.abort();
  await assert.rejects(e.servico.marcarAvisoLido(7, controller.signal));
  assert.equal(e.chamadas.length, 0);
});

test("resposta sem confirmação explícita não é aceita", async () => {
  const e = ambiente();
  for (const [status, data] of [
    [200, {}],
    [200, { lida: false }],
    [200, null],
    [200, "<html>"],
    [204, { lida: true }],
  ]) {
    e.resposta = async (config) => ({ config, status, data, headers: {} });
    await assert.rejects(
      e.servico.marcarAvisoLido(7, new AbortController().signal),
    );
  }
});

test("HTTP 401 mantém a rejeição de sessão e não repete a chamada", async () => {
  const e = ambiente();
  e.resposta = async (config) => {
    throw new axios.AxiosError(
      "recusa sintética",
      "ERR_BAD_REQUEST",
      config,
      null,
      { config, status: 401, data: { error: "Sessão inválida." }, headers: {} },
    );
  };
  await assert.rejects(
    e.servico.marcarAvisoLido(7, new AbortController().signal),
  );
  assert.equal(e.chamadas.length, 1);
  assert.equal(e.rejeitados.length, 1);
  assert.equal(e.token, null);
});

test("troca de conta durante o envio impede aceitar a resposta antiga", async () => {
  const e = ambiente(),
    espera = pendente();
  e.resposta = (config) =>
    espera.promise.then(() => ({
      config,
      status: 200,
      data: { lida: true },
      headers: {},
    }));
  const pedido = e.servico.marcarAvisoLido(7, new AbortController().signal);
  await turno();
  e.trocarToken("outra-sessao-sintetica");
  espera.resolve();
  await assert.rejects(pedido);
  assert.equal(e.chamadas.length, 1);
});

test("tela atualiza somente após confirmação e bloqueia duplo toque", async () => {
  const e = ambiente(),
    espera = pendente(),
    d = e.montar();
  e.resposta = (config) =>
    espera.promise.then(() => ({
      config,
      status: 200,
      data: { lida: true },
      headers: {},
    }));
  d.botao().props.onPress();
  d.botao().props.onPress();
  await turno();
  assert.equal(e.chamadas.length, 1);
  assert.equal(e.recargas, 0);
  espera.resolve();
  await turno();
  d.render();
  assert.equal(e.recargas, 1);
});

test("tela não confirma leitura quando a resposta é inválida", async () => {
  const e = ambiente(),
    d = e.montar();
  e.resposta = async (config) => ({
    config,
    status: 200,
    data: {},
    headers: {},
  });
  d.botao().props.onPress();
  await turno();
  d.render();
  assert.equal(e.recargas, 0);
  assert.ok(todos(d.arvore, "Notice").some((n) => n.props.error));
});

test("desmontar durante o envio cancela e não atualiza a tela antiga", async () => {
  const e = ambiente(),
    espera = pendente(),
    d = e.montar();
  e.resposta = (config) =>
    espera.promise.then(() => ({
      config,
      status: 200,
      data: { lida: true },
      headers: {},
    }));
  d.botao().props.onPress();
  await turno();
  d.sair();
  espera.resolve();
  await turno();
  assert.equal(e.chamadas[0].signal.aborted, true);
  assert.equal(e.recargas, 0);
  assert.equal(d.aposSaida, 0);
});

test("a tela isola o conteúdo por sessão e oferece login para visitante", () => {
  const e = ambiente(),
    tela = e.tela().default,
    props = { navigation: { navigate() {} } };
  const primeira = tela(props);
  e.trocarToken("segunda-sessao-sintetica");
  assert.notEqual(tela(props).key, primeira.key);
  e.trocarToken(null);
  const visitante = tela(props);
  todos(visitante, "AppButton")[0].props.onPress();
  assert.deepEqual(e.login, ["Login"]);
  assert.equal(e.chamadas.length, 0);
});
