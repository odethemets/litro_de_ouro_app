import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { pendenciasPreco, identidadePedido, type PendenciaPreco } from "../../services/pendenciasPreco";
import { api } from "../../services/API";
import { FalhaCadastro, produtosCadastro } from "../../services/cadastroPreco";
import type { Combustivel, PostoCatalogo } from "../../services/catalogoPostos";
import {
  POLITICA_COMUM,
  type PoliticaPrecos,
} from "../../services/politicaPrecos";
import {
  criarEnvioPrecosLote,
  confirmarPrecosLote,
  validarPedidoLote,
  type ConfirmacaoPrecosLote,
  type PedidoPrecosLote,
} from "../../services/precosLote";
import {
  lerTextoPrecos,
  mesclarSugestoes,
  type RascunhoPreco,
  type SugestaoPreco,
} from "../../services/rascunhoPrecos";
import { lerTokenAtivo } from "../../services/sessao";
import { obterPosicao, type PosicaoGps } from "../../utils/localizacao";

export function useCadastroLote(
  posto: PostoCatalogo | undefined,
  preferido: Combustivel,
  token: string,
  atualizar: () => void | Promise<unknown>,
  politica: PoliticaPrecos | null = POLITICA_COMUM,
  usuarioId?: number,
) {
  const [itens, setItens] = useState<RascunhoPreco[]>([]);
  const [texto, setTexto] = useState("");
  const [sugestoes, setSugestoes] = useState<SugestaoPreco[] | null>(null);
  const [revisao, setRevisao] = useState<PedidoPrecosLote | null>(null);
  const [confirmacao, setConfirmacao] = useState<ConfirmacaoPrecosLote | null>(
    null,
  );
  const [falha, setFalha] = useState<FalhaCadastro | null>(null);
  const [aviso, setAviso] = useState("");
  const [local, setLocal] = useState<PosicaoGps | null>(null);
  const [checandoGps, setChecandoGps] = useState(false);
  const [enviando, setEnviando] = useState(false);

  const montado = useRef(true);
  const configurado = useRef<number | null>(null);
  const gpsOcupado = useRef(false);
  const emEnvio = useRef(false);
  const envio = useRef<ReturnType<typeof criarEnvioPrecosLote> | null>(null);
  const pendencia = useRef<PendenciaPreco | null>(null);
  const versaoPendencia = useRef(0);
  const postoId = posto?.id;
  const apiBase = api.defaults?.baseURL ?? "";
  const idempotente = politica?.idempotenciaDisponivel === true;
  const storage = useMemo(() => idempotente && usuarioId && postoId ? pendenciasPreco(AsyncStorage, apiBase, usuarioId, postoId) : null,
    [idempotente, usuarioId, postoId, apiBase]);

  const incerto = falha?.tipo === "incerto";
  const bloqueado =
    !politica || enviando || incerto || !!confirmacao || !!revisao;

  useEffect(() => {
    montado.current = true;
    return () => {
      montado.current = false;
    };
  }, []);

  useEffect(() => {
    pendencia.current = null;
    const versao = ++versaoPendencia.current;
    let cancelado = false;
    if (storage) void storage.ler().then((salvo) => {
      if (cancelado || lerTokenAtivo() !== token || versao !== versaoPendencia.current) return;
      pendencia.current = salvo;
      if (salvo) setFalha(new FalhaCadastro("incerto", "Existe um envio salvo. Confira a confirmação antes de registrar novamente."));
    }).catch(() => {
      if (!cancelado && versao === versaoPendencia.current) setFalha(new FalhaCadastro("incerto", "Não foi possível ler a pendência salva. Confira sua atividade."));
    });
    return () => { cancelado = true; };
  }, [storage, token]);

  useEffect(() => {
    if (!posto) return;

    if (configurado.current === posto.id) {
      // Preserva edições e inclui produtos liberados durante o cadastro.
      setItens((atuais) => {
        const novos = produtosCadastro(posto).filter(
          (p) => !atuais.some((i) => i.codigo === p.codigo),
        );

        return novos.length
          ? [
              ...atuais,
              ...novos.map((p) => ({
                codigo: p.codigo,
                textoPreco: "",
                fotoUrl: null,
                selecionado: false,
              })),
            ]
          : atuais;
      });
      return;
    }

    configurado.current = posto.id;

    setItens(
      produtosCadastro(posto).map((p) => ({
        codigo: p.codigo,
        textoPreco: "",
        fotoUrl: null,
        selecionado: p.codigo === preferido,
      })),
    );

    setTexto("");
    setSugestoes(null);
    setRevisao(null);
    setConfirmacao(null);
    setFalha(null);
    setAviso("");
    setLocal(null);
  }, [posto, preferido]);

  useEffect(() => {
    if (!politica) {
      envio.current = null;
      return;
    }

    envio.current = criarEnvioPrecosLote({
      administrativo: politica.administrativo,
      tokenAtual: () => (montado.current ? lerTokenAtivo() : null),

      obterGps: async () => {
        const gps = await obterPosicao("registro");
        if (montado.current) setLocal(gps);
        return gps;
      },

      postar: (payload, sessao, chave) =>
        api.post("/precos/lote", payload, {
          timeout: 45000,
          headers: { Authorization: "Bearer " + sessao, ...(chave ? { "Idempotency-Key": chave } : {}) },
        }),
    });

    return () => {
      envio.current = null;
    };
  }, [politica]);

  const limparComprovante = useCallback(() => {
    setItens((atuais) => atuais.map((i) => ({ ...i, fotoUrl: null })));
    setSugestoes(null);
  }, []);

  function alterar(codigo: Combustivel, mudanca: Partial<RascunhoPreco>) {
    if (bloqueado) return;

    setItens((atuais) =>
      atuais.map((i) =>
        i.codigo === codigo ? { ...i, ...mudanca, codigo } : i,
      ),
    );

    setFalha(null);
    setAviso("");
  }

  function receberFoto(valores: SugestaoPreco[]) {
    if (bloqueado || !posto) return;

    const permitidos = produtosCadastro(posto).map((p) => p.codigo);

    if (
      !valores.length ||
      valores.some((v) => !permitidos.includes(v.codigo))
    ) {
      setFalha(
        new FalhaCadastro(
          "validacao",
          "A leitura contém um produto indisponível neste posto.",
        ),
      );
      return;
    }

    setSugestoes(valores.map((i) => ({ ...i })));
    setFalha(null);
    setAviso("");
  }

  function lerTexto() {
    if (bloqueado || !posto) return;

    try {
      setSugestoes(
        lerTextoPrecos(
          texto,
          produtosCadastro(posto).map((p) => p.codigo),
        ),
      );
      setFalha(null);
    } catch (erro) {
      setFalha(
        erro instanceof FalhaCadastro
          ? erro
          : new FalhaCadastro("validacao", "Confira o texto informado."),
      );
    }
  }

  function preencher(substituir: boolean) {
    if (bloqueado || !sugestoes) return;

    try {
      setItens(mesclarSugestoes(itens, sugestoes, substituir));
      setSugestoes(null);
      setFalha(null);
      setAviso(
        "Confira os campos preenchidos e selecione somente os preços que deseja registrar.",
      );
    } catch (erro) {
      setFalha(
        erro instanceof FalhaCadastro
          ? erro
          : new FalhaCadastro("validacao", "Confira as sugestões."),
      );
    }
  }

  function revisar() {
    if (bloqueado || !posto || checandoGps) return;

    try {
      setRevisao(
        validarPedidoLote({
          posto,
          token,
          itens: itens.filter((i) => i.selecionado),
        }),
      );

      setFalha(null);
      setSugestoes(null);
      setAviso("");
    } catch (erro) {
      setFalha(
        erro instanceof FalhaCadastro
          ? erro
          : new FalhaCadastro("validacao", "Revise os preços selecionados."),
      );
    }
  }

  async function enviar() {
    const servico = envio.current;

    if (
      !politica ||
      !servico ||
      emEnvio.current ||
      !revisao ||
      incerto ||
      confirmacao
    )
      return;

    emEnvio.current = true;
    versaoPendencia.current++;
    setEnviando(true);
    setFalha(null);
    setAviso("");

    const pedido = revisao;

    try {
      if (storage) {
        const salvo = await storage.ler();
        if (salvo && identidadePedido(salvo.pedido) !== identidadePedido(pedido)) {
          throw new FalhaCadastro("incerto", "Confira o envio salvo antes de alterar o lote.");
        }
        pendencia.current = salvo ?? await storage.gravar(pedido);
      }
      const resultado = await servico.enviar({ ...pedido, chaveCliente: pendencia.current?.chave });
      if (!montado.current || lerTokenAtivo() !== token) return;

      setConfirmacao(resultado);
      setRevisao(null);
      setItens((atuais) =>
        atuais.map((i) => ({ ...i, textoPreco: "", fotoUrl: null })),
      );
      if (storage) {
        try { await storage.limpar(); pendencia.current = null; }
        catch { setAviso("Preços confirmados. A confirmação poderá ser consultada novamente neste dispositivo."); }
      }

      // Falha ao recarregar não transforma cadastro confirmado em incerto.
      try {
        await atualizar();
      } catch {
        if (montado.current) {
          setAviso(
            "Preços confirmados. Atualize o catálogo para conferir os valores.",
          );
        }
      }
    } catch (erro) {
      if (montado.current && lerTokenAtivo() === token) {
        if (storage && erro instanceof FalhaCadastro &&
            (erro.semGravacaoConfirmada || erro.tipo === "gps" || erro.tipo === "validacao")) {
          try { await storage.limpar(); pendencia.current = null; }
          catch { setAviso("Não foi possível limpar o rascunho. Confira a pendência antes de alterar os valores."); }
        }
        setFalha(
          erro instanceof FalhaCadastro
            ? erro
            : new FalhaCadastro(
                "incerto",
                "Não foi possível confirmar o lote. Confira sua atividade antes de tentar novamente.",
              ),
        );
      }
    } finally {
      emEnvio.current = false;
      if (montado.current) setEnviando(false);
    }
  }

  async function conferirEnvio() {
    if (emEnvio.current || !storage) return;
    emEnvio.current = true;
    versaoPendencia.current++;
    setEnviando(true);
    try {
      const salvo = pendencia.current ?? await storage.ler();
      if (!salvo) throw new Error("Não há identificador salvo neste dispositivo. Confira sua atividade.");
      pendencia.current = salvo;
      const resposta = await api.get(`/precos/pedidos/${salvo.chave}`);
      if (!montado.current || lerTokenAtivo() !== token) return;
      const administrativo = (resposta.data as { administrativo?: boolean }).administrativo === true;
      const resultado = confirmarPrecosLote(201, resposta.data, { ...salvo.pedido, token }, administrativo);
      setConfirmacao(resultado);
      setRevisao(null);
      setFalha(null);
      try { await storage.limpar(); pendencia.current = null; } catch { /* Recibo permanece recuperável. */ }
      try { await atualizar(); } catch { setAviso("Envio confirmado. Atualize o catálogo para conferir os valores."); }
    } catch (erro) {
      if (!montado.current || lerTokenAtivo() !== token) return;
      const status = (erro as { response?: { status?: number } })?.response?.status;
      if (status === 404 && pendencia.current) {
        setRevisao({ ...pendencia.current.pedido, token });
        setFalha(null);
        setAviso("Ainda não há confirmação. Revise e tente novamente: a mesma chave será preservada.");
      } else setFalha(new FalhaCadastro("incerto", "Não foi possível conferir o envio. A chave foi preservada; não faça outro cadastro."));
    } finally {
      emEnvio.current = false;
      if (montado.current) setEnviando(false);
    }
  }

  async function verificarGps() {
    if (!politica?.exigeGps || gpsOcupado.current || bloqueado) return;

    gpsOcupado.current = true;
    setChecandoGps(true);
    setAviso("");

    try {
      const gps = await obterPosicao("registro");
      if (montado.current) setLocal(gps);
    } catch (erro) {
      if (montado.current) {
        setLocal(null);
        setAviso(
          erro instanceof Error ? erro.message : "Localização indisponível.",
        );
      }
    } finally {
      gpsOcupado.current = false;
      if (montado.current) setChecandoGps(false);
    }
  }

  function novo() {
    if (enviando) return;

    setConfirmacao(null);
    setRevisao(null);
    setFalha(null);
    setSugestoes(null);
    setTexto("");
    setAviso("");
    setItens((atuais) =>
      atuais.map((i) => ({ ...i, textoPreco: "", fotoUrl: null })),
    );
  }

  return {
    permissaoConfirmada: politica !== null,
    administrativo: politica?.administrativo === true,
    itens,
    texto,
    setTexto,
    sugestoes,
    setSugestoes,
    revisao,
    setRevisao,
    confirmacao,
    falha,
    aviso,
    local,
    checandoGps,
    enviando,
    incerto,
    podeConferirEnvio: !!storage,
    bloqueado,
    alterar,
    receberFoto,
    lerTexto,
    preencher,
    revisar,
    enviar,
    conferirEnvio,
    verificarGps,
    limparComprovante,
    novo,
  };
}

export type CadastroLote = ReturnType<typeof useCadastroLote>;
