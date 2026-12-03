// Extrai o inicializador comum do HTML nativo para execução direta no navegador.
// O arquivo gerado é código estático, sem eval em runtime e sem duplicação manual.
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");
const { loadProjectEnv } = require("@expo/env");

function gerarMapa({ raiz = path.resolve(__dirname, ".."), ambiente = process.env, escrever = true } = {}) {
  const permitidos = new Set([
    path.join(raiz, "src/components/mapa/mapaHtml.ts"),
    path.join(raiz, "src/utils/precisaoGps.ts"),
  ]);
  function carregar(arquivo) {
    if (!permitidos.has(arquivo)) throw new Error("Dependência inesperada no documento do mapa.");
    const codigo = ts.transpileModule(fs.readFileSync(arquivo, "utf8"), {
      compilerOptions: { module: ts.ModuleKind.CommonJS },
    }).outputText;
    const modulo = { exports: {} };
    vm.runInNewContext(codigo, {
      module: modulo, exports: modulo.exports, process: { env: ambiente },
      require: (id) => carregar(path.resolve(path.dirname(arquivo), id + ".ts")),
    });
    return modulo.exports;
  }
  const html = carregar(path.join(raiz, "src/components/mapa/mapaHtml.ts")).MAPA_HTML;
  const script = html.match(/<script>([\s\S]*?)<\/script>/)?.[1];
  const corpo = script?.match(/^\s*\(function \(\) \{([\s\S]*)\}\)\(\);\s*$/)?.[1];
  if (!corpo || !corpo.includes("L.map('mapa',")) throw new Error("Inicializador do mapa incompatível.");
  const semConfig = corpo.replace(/  var CFG = .*;\r?\n/, "");
  if (semConfig === corpo) throw new Error("Configuração do mapa não encontrada.");
  const codigo = '// Gerado por scripts/gerar-mapa-web.cjs; altere mapaHtml.ts.\n'
    + 'module.exports = function iniciarMapa(L, window, document, CFG) {\n'
    + semConfig.replace("L.map('mapa',", "L.map(document.getElementById('mapa'),")
    + '\nreturn { remover: function () { clearTimeout(tRegiao); mapa.remove(); } };\n};\n';
  const destino = path.join(raiz, "src/components/mapa/mapaRuntime.gerado.js");
  const css = html.match(/<style>([\s\S]*?)<\/style>/)?.[1]
    ?.replace(/\s*html, body, #mapa \{[^}]*\}/, "")
    .replace(/\s*body \{[^}]*\}/, "");
  if (!css) throw new Error("Estilos do mapa não encontrados.");
  if (escrever) {
    if (!fs.existsSync(destino) || fs.readFileSync(destino, "utf8") !== codigo) fs.writeFileSync(destino, codigo);
    const destinoCss = path.join(raiz, "src/components/mapa/mapaRuntime.gerado.css");
    if (!fs.existsSync(destinoCss) || fs.readFileSync(destinoCss, "utf8") !== css) fs.writeFileSync(destinoCss, css);
  }
  return codigo;
}

module.exports = { gerarMapa };
if (require.main === module) {
  const raiz = path.resolve(__dirname, "..");
  loadProjectEnv(raiz, { mode: "development", silent: true });
  gerarMapa({ raiz });
}
