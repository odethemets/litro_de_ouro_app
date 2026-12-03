import { useFocusEffect } from "@react-navigation/native";
import { useCallback, useRef, useState } from "react";
import { useAuth } from "../contexts/AuthContext";

export function useConsultaConta<T>(
  carregar: (signal: AbortSignal, antes?: string) => Promise<T>,
  ativo = true,
  paginado = false,
) {
  const { userToken } = useAuth();

  const [estado, setEstado] = useState<{
    token: string | null;
    dados: T | null;
    loading: boolean;
    erro: boolean;
    revisao: number;
  }>({
    token: null,
    dados: null,
    loading: true,
    erro: false,
    revisao: -1,
  });

  const [revisao, setRevisao] = useState(0);
  const sequencia = useRef(0);
  const mais = useRef<AbortController | null>(null);
  const [loadingMais, setLoadingMais] = useState(false);
  const [erroMais, setErroMais] = useState(false);

  useFocusEffect(
    useCallback(() => {
      if (!ativo || !userToken) return;

      const controller = new AbortController();
      const numero = ++sequencia.current;
      mais.current?.abort();
      mais.current = null;
      setLoadingMais(false);
      setErroMais(false);

      setEstado((atual) => ({
        token: userToken,
        dados: atual.token === userToken ? atual.dados : null,
        loading: true,
        erro: false,
        revisao,
      }));

      void carregar(controller.signal)
        .then((dados) => {
          if (!controller.signal.aborted && numero === sequencia.current) {
            setEstado({
              token: userToken,
              dados,
              loading: false,
              erro: false,
              revisao,
            });
          }
        })
        .catch(() => {
          if (!controller.signal.aborted && numero === sequencia.current) {
            setEstado((atual) => ({
              ...atual,
              loading: false,
              erro: true,
            }));
          }
        });

      return () => {
        controller.abort();
        mais.current?.abort();
        mais.current = null;
        sequencia.current++;
      };
    }, [ativo, userToken, carregar, revisao]),
  );

  const atual = estado.token === userToken && Boolean(userToken);

  async function carregarMais() {
    type Pagina = { itens: { id: number }[]; proximo_cursor?: string | null };
    const anterior = estado.dados as (T & Pagina) | null;
    if (!paginado || !ativo || !atual || estado.loading || estado.revisao !== revisao || estado.erro || mais.current || !anterior?.proximo_cursor || !anterior.itens.length) return;
    const controller = new AbortController();
    mais.current = controller;
    const numero = sequencia.current;
    setLoadingMais(true);
    setErroMais(false);
    try {
      const pagina = await carregar(controller.signal, anterior.proximo_cursor) as T & Pagina;
      if (controller.signal.aborted || numero !== sequencia.current) return;
      if (!Array.isArray(pagina.itens) || pagina.proximo_cursor === anterior.proximo_cursor ||
          pagina.itens.some((item) => item.id >= anterior.itens[anterior.itens.length - 1].id)) {
        throw new Error("Paginação incompatível.");
      }
      setEstado((s) => s.token === userToken && s.dados === anterior ? {
        ...s, dados: { ...anterior, ...pagina, itens: [...anterior.itens, ...pagina.itens] },
      } : s);
    } catch {
      if (!controller.signal.aborted && numero === sequencia.current) setErroMais(true);
    } finally {
      if (mais.current === controller) {
        mais.current = null;
        setLoadingMais(false);
      }
    }
  }

  return {
    dados: atual ? estado.dados : null,
    loading: !atual || estado.loading || estado.revisao !== revisao,
    erro: atual && estado.revisao === revisao && estado.erro,
    carregarMais,
    loadingMais: atual && loadingMais,
    erroMais: atual && erroMais,
    atualizar: () => setRevisao((value) => value + 1),
  };
}
