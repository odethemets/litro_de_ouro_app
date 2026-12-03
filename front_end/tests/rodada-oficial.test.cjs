const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs"),
  path = require("node:path"),
  vm = require("node:vm");
const ts = require("typescript");
const apoio = require("./apoio-servicos.cjs");
const apoioWeb = require("./apoio-leitor-totem.cjs");

for (const plataforma of ["web", "android", "ios"]) {
  test(`${plataforma}: seleciona dois preços da foto sem cadastrar na leitura`, async () => {
    const motor = plataforma === "web" ? apoioWeb : apoio;
    const e = motor.ambiente();
    e.plataforma = plataforma;
    const resposta = async () => ({
      data: { sucesso: true, precos: { "Gasolina Comum": 6.19, Etanol: 4.29 } },
    });
    if (plataforma === "web") e.postImpl = resposta;
    else e.post = resposta;
    const recebidos = [];
    const d = motor.montar(e.leitor.ConteudoLeitor, {
      postoId: 11,
      token: e.auth.token,
      bloqueado: false,
      usar() {
        throw Error("Não encaminhar só um preço");
      },
      usarVarios: (v) => recebidos.push(v),
      limparComprovante() {},
    });

    await motor.clicar(d, "Escolher foto do totem");
    await motor.clicar(d, "Ler preços da foto");
    assert.equal(recebidos.length, 0);

    await motor.clicar(d, "Selecionado: Etanol: R$ 4,29 / L");
    assert.ok(motor.botao(d, "Revisar 1 preço lido"));

    await motor.clicar(d, "Selecionar: Etanol: R$ 4,29 / L");
    await motor.clicar(d, "Revisar 2 preços lidos");

    assert.deepEqual(
      Array.from(recebidos[0], (v) => v.codigo),
      ["gasolina_comum", "etanol"],
    );
    assert.equal(e.chamadas.length, 1);
    assert.equal(e.chamadas[0][plataforma === "web" ? 0 : 1], "/ia/ler-totem");

    await motor.clicar(d, "Selecionado: Gasolina Comum: R$ 6,19 / L");
    await motor.clicar(d, "Selecionado: Etanol: R$ 4,29 / L");
    assert.equal(motor.botao(d, "Revisar 0 preços lidos").props.disabled, true);
    motor.botao(d, "Revisar 0 preços lidos").props.onPress();
    assert.equal(recebidos.length, 1);
  });
}

function encontrar(no, predicado) {
  if (Array.isArray(no))
    return no.map((n) => encontrar(n, predicado)).find(Boolean);
  if (!no || typeof no !== "object") return undefined;
  return predicado(no) ? no : encontrar(no.props?.children, predicado);
}

// Hooks/componentes reais; fronteiras de RN, rede e navegação simuladas.
function tela(arquivo) {
  const e = {
    slots: [],
    effects: [],
    calls: [],
    scrolls: [],
    navega: [],
    i: 0,
    dirty: false,
  };

  const hooks = {
    useState(initial) {
      const i = e.i++;
      if (!(i in e.slots))
        e.slots[i] = typeof initial === "function" ? initial() : initial;

      return [
        e.slots[i],
        (v) => {
          e.slots[i] = typeof v === "function" ? v(e.slots[i]) : v;
          e.dirty = true;
        },
      ];
    },
    useRef(initial) {
      const i = e.i++;
      if (!(i in e.slots)) e.slots[i] = { current: initial };
      return e.slots[i];
    },
    useEffect(fn, deps) {
      const i = e.i++,
        old = e.slots[i];
      if (!old || deps.some((v, j) => !Object.is(v, old.deps[j])))
        e.effects.push(() => {
          old?.cleanup?.();
          e.slots[i] = { deps, cleanup: fn() };
        });
    },
    useCallback: (fn) => fn,
    useMemo: (fn) => fn(),
  };

  const posto = {
    id: 11,
    nome: "Posto teste",
    endereco: "Rua teste",
    tipo_posto: "Posto",
    combustiveis: ["gasolina_comum", "etanol"].map((codigo) => ({
      codigo,
      disponivel: true,
    })),
  };

  const politica = { administrativo: true, exigeGps: false, karmaPorPreco: 0 };
  const cache = new Map();
  const jsx = (type, props, key) => ({ type, props: props || {}, key });

  e.post = async () => {
    throw {
      axios: true,
      response: {
        status: 403,
        data: { error: "Senha atual incorreta." },
      },
    };
  };

  function load(rel) {
    if (cache.has(rel)) return cache.get(rel);

    const abs = path.resolve(__dirname, "../src", rel);
    let source = fs.readFileSync(abs, "utf8");

    if (rel === "screens/AdicionarPreco/index.tsx")
      source += "\nexport { FormularioPreco };";

    const out = ts.transpileModule(source, {
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        target: ts.ScriptTarget.ES2022,
        jsx: ts.JsxEmit.ReactJSX,
      },
    }).outputText;

    const module = { exports: {} };
    const imports = {
      react: hooks,
      "@react-native-async-storage/async-storage": { __esModule: true, default: {
        getItem: async () => null, setItem: async () => {}, removeItem: async () => {},
      } },
      "react/jsx-runtime": { jsx, jsxs: jsx },
      "react-native": {
        View: "View",
        Text: "Text",
        ScrollView: "ScrollView",
        Pressable: "Pressable",
        KeyboardAvoidingView: "KeyboardAvoidingView",
        Platform: { OS: "web" },
        useWindowDimensions: () => ({ width: 390 }),
      },
      "react-native-safe-area-context": { SafeAreaView: "SafeAreaView" },
      "@react-navigation/native": {
        useNavigation: () => ({ navigate: (...a) => e.navega.push(a) }),
      },
      axios: { isAxiosError: (err) => err?.axios === true },
    };

    vm.runInNewContext(out, {
      module,
      exports: module.exports,
      Error,
      Date,
      Set,
      AbortController,
      require(name) {
        if (imports[name]) return imports[name];

        if (name.endsWith("/design") && !name.endsWith("/theme/design"))
          return {
            ...Object.fromEntries(
              ["AppButton", "AppField", "Notice", "Page", "Surface"].map(
                (n) => [n, n],
              ),
            ),
            useAppTheme: () => ({ colors: {} }),
          };

        if (name.endsWith("/AuthContext"))
          return {
            useAuth: () => ({
              perfil: { nome: "Teste", email: "atual@example.test" },
              userToken: "sessao-teste",
              signOut: () => e.navega.push("logout"),
            }),
          };

        if (name.endsWith("/FiltrosPostosContext"))
          return {
            useFiltrosPostos: () => ({
              filtros: { referencia: "gasolina_comum" },
              recarregar() {},
            }),
          };

        if (name.endsWith("/useConsultaConta"))
          return {
            useConsultaConta: (fn) => ({
              loading: false,
              dados: fn.name === "carregarPolitica" ? politica : [posto],
              atualizar() {},
            }),
          };

        if (name.endsWith("/leitor-totem"))
          return { LeitorTotem: "LeitorTotem" };

        if (name.endsWith("/seletor-posto"))
          return { SeletorPosto: "SeletorPosto" };

        if (name.endsWith("/sessao"))
          return { lerTokenAtivo: () => "sessao-teste" };

        if (name.endsWith("/localizacao"))
          return {
            obterPosicao: () => {
              throw Error("Admin não deve pedir GPS");
            },
          };

        if (name.endsWith("/API"))
          return {
            api: {
              post: async (...a) => {
                e.calls.push(a);
                return e.post(...a);
              },
            },
          };

        const base = path.resolve(path.dirname(abs), name);
        const ext = [".ts", ".tsx"].find((ext) => fs.existsSync(base + ext));

        if (!ext) throw Error("Import não simulado: " + name);

        return load(
          path.relative(path.resolve(__dirname, "../src"), base + ext),
        );
      },
    });

    cache.set(rel, module.exports);
    return module.exports;
  }

  const mod = load(arquivo);
  const component = mod.FormularioPreco || mod.default;

  e.render = () => {
    for (let n = 0; n < 20; n++) {
      e.dirty = false;
      e.i = 0;
      e.effects = [];
      e.tree = component({
        parametros: { postoId: 11 },
        token: "sessao-teste",
      });

      for (const node of apoio.todos(e.tree, "ScrollView"))
        if (node.props.ref)
          node.props.ref.current = {
            scrollTo: (args) => e.scrolls.push(args),
          };

      for (const fn of e.effects) fn();
      if (!e.dirty) return;
    }

    throw Error("Render não estabilizou");
  };

  e.render();

  e.button = (label) => {
    const b = apoio
      .todos(e.tree, "AppButton")
      .find((n) => n.props.label === label);
    assert.ok(b, label);
    return b;
  };

  return e;
}

test("senha incorreta aparece junto ao botão de e-mail sem sair da tela", async () => {
  const e = tela("screens/DadosPessoais/index.tsx");

  apoio
    .todos(e.tree, "AppField")
    .find((n) => n.props.label === "Novo e-mail")
    .props.onChangeText("novo@example.test");

  encontrar(e.tree, (n) => n.props?.label === "Senha atual").props.onChangeText(
    "valor-sintetico",
  );

  e.render();

  e.button("Enviar código ao novo e-mail").props.onPress();
  await apoio.turno();
  e.render();

  const surface = apoio
    .todos(e.tree, "Surface")
    .find((n) =>
      apoio
        .todos(n, "AppButton")
        .some((b) => b.props.label === "Enviar código ao novo e-mail"),
    );

  assert.ok(
    apoio
      .todos(surface, "Notice")
      .some(
        (n) => n.props.error && n.props.children === "Senha atual incorreta.",
      ),
  );

  assert.equal(e.navega.length, 0);
  assert.equal(e.calls.length, 1);

  assert.equal(
    apoio
      .todos(e.tree, "AppField")
      .some((n) => n.props.label === "Código recebido no novo e-mail"),
    false,
  );
});

test("revisão web em largura mobile conserva dois preços e volta a editar sem navegar", () => {
  const e = tela("screens/AdicionarPreco/index.tsx");

  const componente = (name) => encontrar(e.tree, (n) => n.type?.name === name);

  apoio.todos(e.tree, "LeitorTotem")[0].props.usarVarios([
    {
      codigo: "gasolina_comum",
      textoPreco: "6.19",
      fotoUrl: null,
    },
    {
      codigo: "etanol",
      textoPreco: "4.29",
      fotoUrl: null,
    },
  ]);

  e.render();
  componente("SugestoesPrecos").props.form.preencher(false);
  e.render();

  e.button("Revisar 2 preços").props.onPress();
  e.render();

  const revisao = componente("RevisaoPrecos");
  assert.equal(revisao.props.form.revisao.itens.length, 2);

  assert.ok(
    apoio.todos(e.tree, "View").some((n) => n.props.style?.display === "none"),
  );

  assert.equal(
    JSON.stringify(e.scrolls.at(-1)),
    JSON.stringify({ y: 0, animated: false }),
  );

  revisao.props.form.setRevisao(null);
  e.render();

  assert.equal(componente("RevisaoPrecos"), undefined);
  assert.equal(e.button("Revisar 2 preços").props.disabled, false);
  assert.equal(e.navega.length, 0);
  assert.equal(e.calls.length, 0);
});
