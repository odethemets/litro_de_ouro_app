import type { PedidoPrecosLote } from "./precosLote";

export interface PendenciaPreco {
  chave: string;
  pedido: Omit<PedidoPrecosLote, "token">;
  criadoEm: string;
}
export interface ArmazenamentoPendencias {
  getItem(chave: string): Promise<string | null>;
  setItem(chave: string, valor: string): Promise<void>;
  removeItem(chave: string): Promise<void>;
}

export function novaChavePreco() {
  // Não é credencial. Uma colisão é recusada pelo hash no servidor.
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID().replace(/-/g, "");
  return Array.from({ length: 4 }, () => Math.floor(Math.random() * 0x100000000).toString(16).padStart(8, "0")).join("");
}

export function identidadePedido(pedido: Omit<PedidoPrecosLote, "token">) {
  return JSON.stringify({ posto: pedido.posto.id, itens: pedido.itens.map((i) => [i.codigo, i.textoPreco, i.fotoUrl ?? null]) });
}

export function pendenciasPreco(storage: ArmazenamentoPendencias, api: string, usuario: number, posto: number) {
  const chave = "ldo.preco-pendente.v1." + encodeURIComponent(api) + "." + usuario + "." + posto;
  return {
    async ler(): Promise<PendenciaPreco | null> {
      const bruto = await storage.getItem(chave);
      if (!bruto) return null;
      const valor = JSON.parse(bruto) as PendenciaPreco;
      if (!valor || !/^[a-f0-9]{32}$/.test(valor.chave) || valor.pedido?.posto?.id !== posto ||
          !Array.isArray(valor.pedido.itens) || !valor.pedido.itens.length || valor.pedido.itens.length > 6 ||
          "token" in valor.pedido) throw new Error("Pendência de envio inválida. Confira sua atividade.");
      return valor;
    },
    async gravar(pedido: PedidoPrecosLote): Promise<PendenciaPreco> {
      // Não persiste JWT ou coordenadas GPS; somente rascunho e chave de negócio.
      const valor: PendenciaPreco = { chave: novaChavePreco(),
        pedido: { posto: pedido.posto, itens: pedido.itens }, criadoEm: new Date().toISOString() };
      await storage.setItem(chave, JSON.stringify(valor));
      return valor;
    },
    limpar: () => storage.removeItem(chave),
  };
}

export async function limparPendenciasConta(storage: { getAllKeys(): Promise<readonly string[]>; multiRemove(chaves: string[]): Promise<void> }, api: string, usuario: number) {
  const prefixo = "ldo.preco-pendente.v1." + encodeURIComponent(api) + "." + usuario + ".";
  const chaves = (await storage.getAllKeys()).filter((chave) => chave.startsWith(prefixo));
  if (chaves.length) await storage.multiRemove(chaves);
}
