const test = require("node:test");
const assert = require("node:assert/strict");
const { mkdtempSync, writeFileSync, rmSync } = require("node:fs");
const { tmpdir } = require("node:os");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { exportar } = require("../scripts/export-web.cjs");

function ambiente(t, conteudo) {
  const raiz = mkdtempSync(path.join(tmpdir(), "ldo-export-"));
  t.after(() => rmSync(raiz, { recursive: true, force: true }));
  writeFileSync(path.join(raiz, ".env.local"), conteudo);
  return raiz;
}

test("HTTP carregado do dotenv bloqueia o export antes de compilar", (t) => {
  const raiz = ambiente(t, "EXPO_PUBLIC_API_URL=http://127.0.0.1:5000\n");
  let chamadas = 0;
  const codigo = exportar({ raiz, ambiente: {}, executar(bin, args, opcoes) {
    chamadas++;
    return spawnSync(bin, args, { ...opcoes, stdio: "pipe" });
  } });
  assert.equal(codigo, 1);
  assert.equal(chamadas, 1);
});

test("HTTPS validado é o mesmo enviado ao Expo, com precedência do ambiente", (t) => {
  const raiz = ambiente(t, "EXPO_PUBLIC_API_URL=http://127.0.0.1:5000\n");
  const chamadas = [];
  const codigo = exportar({ raiz, ambiente: { EXPO_PUBLIC_API_URL: "https://api.example.invalid" },
    prepararMapa({ ambiente: env }) { assert.equal(env.EXPO_PUBLIC_API_URL, "https://api.example.invalid"); },
    argumentos: ["--output-dir", "export-teste"], executar(bin, args, opcoes) {
      chamadas.push({ args, env: opcoes.env });
      if (chamadas.length === 1) return spawnSync(bin, args, { ...opcoes, stdio: "pipe" });
      return { status: 7 };
    } });
  assert.equal(codigo, 7);
  assert.equal(chamadas.length, 2);
  assert.equal(chamadas[0].env.EXPO_PUBLIC_API_URL, chamadas[1].env.EXPO_PUBLIC_API_URL);
  assert.equal(chamadas[1].env.EXPO_PUBLIC_API_URL, "https://api.example.invalid");
  assert.deepEqual(chamadas[1].args.slice(-2), ["--output-dir", "export-teste"]);
});

test("URL com segredo não é impressa na mensagem de configuração", () => {
  const resultado = spawnSync(process.execPath, [require.resolve("../scripts/check-vercel-env.cjs")], {
    encoding: "utf8", env: { ...process.env, EXPO_PUBLIC_API_URL: "https://teste:valor-privado@api.example.invalid" },
  });
  assert.equal(resultado.status, 1);
  assert.ok(!resultado.stderr.includes("valor-privado"));
});
