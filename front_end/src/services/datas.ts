// Datas civis não são instantes. Um relógio sem offset permanece ambíguo.
function partesValidas(valor: string) {
  const partes = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d{1,6})?)?)?$/.exec(valor);
  if (!partes) return null;
  const [, ano, mes, dia, hora = "00", minuto = "00", segundo = "00"] = partes;
  const data = new Date(Date.UTC(Number(ano), Number(mes) - 1, Number(dia)));
  return data.getUTCFullYear() === Number(ano) && data.getUTCMonth() === Number(mes) - 1
    && data.getUTCDate() === Number(dia) && Number(hora) < 24
    && Number(minuto) < 60 && Number(segundo) < 60 ? partes : null;
}

export function instanteExplicito(valor: unknown): number {
  if (typeof valor !== "string" || !/(?:Z|[+-]\d{2}:\d{2})$/.test(valor)) return NaN;
  const semOffset = valor.replace(/(?:Z|[+-]\d{2}:\d{2})$/, "");
  if (!semOffset.includes("T") || !partesValidas(semOffset)) return NaN;
  return Date.parse(valor);
}

export function formatarData(valor: unknown, ausente = "Data indisponível") {
  if (typeof valor !== "string") return ausente;
  const instante = instanteExplicito(valor);
  if (Number.isFinite(instante)) {
    return new Date(instante).toLocaleString("pt-BR", { timeZone: "America/Fortaleza" });
  }
  const partes = partesValidas(valor);
  if (!partes) return ausente;
  const [, ano, mes, dia] = partes;
  if (valor.length === 10) return `${dia}/${mes}/${ano}`;
  return `${dia}/${mes}/${ano} ${valor.slice(11)} (fuso não informado)`;
}
