// Carrega a mesma configuração de produção que o Expo exportará e valida antes
// de gerar um bundle. Não modifica .env nem troca silenciosamente o backend.
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { loadProjectEnv } = require("@expo/env");
const { gerarMapa } = require("./gerar-mapa-web.cjs");

function exportar({
  raiz = path.resolve(__dirname, ".."),
  ambiente = process.env,
  executar = spawnSync,
  prepararMapa = gerarMapa,
  argumentos = [],
} = {}) {
  const env = { ...ambiente };
  loadProjectEnv(raiz, { mode: "production", systemEnv: env, silent: true, force: true });
  // O checker recebe exatamente o ambiente que o processo do Expo herdará.
  const validacao = executar(process.execPath, [path.join(__dirname, "check-vercel-env.cjs")], {
    cwd: raiz, env, stdio: "inherit",
  });
  if (validacao.status !== 0) return validacao.status ?? 1;
  prepararMapa({ raiz, ambiente: env });
  const cli = path.join(path.dirname(require.resolve("expo/package.json")), "bin/cli");
  const resultado = executar(process.execPath, [cli, "export", "--platform", "web", ...argumentos], {
    cwd: raiz, env, stdio: "inherit",
  });
  return resultado.status ?? 1;
}

module.exports = { exportar };
if (require.main === module) process.exitCode = exportar({ argumentos: process.argv.slice(2) });
