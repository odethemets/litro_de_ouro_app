import React, { forwardRef, useCallback, useEffect, useImperativeHandle, useRef } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { CONFIG_MAPA } from "./mapaHtml";
import iniciarMapa, { type DocumentoMapa, type JanelaMapa } from "./mapaRuntime.gerado";
import type { MapaLeafletHandle, MapaLeafletProps } from "./tipos";
import { useMapaBridge } from "./useMapaBridge";
import "leaflet/dist/leaflet.css";
import "./mapaRuntime.gerado.css";

// Leaflet vem do pacote local. O inicializador é gerado do mesmo HTML nativo.
// Sem iframe opaco ou scripts de CDN, os tiles recebem a origem real do site.
const MapaLeaflet = forwardRef<MapaLeafletHandle, MapaLeafletProps>(function MapaLeaflet(
  { postos, usuario, onSelecionarPosto, onRegiaoMudou }, ref,
) {
  const elemento = useRef<HTMLDivElement>(null);
  const adaptador = useRef<{ receber: (json: string) => void } | null>(null);
  const enviarBruto = useCallback((json: string) => adaptador.current?.receber(json), []);
  const abrirLink = useCallback((url: string) => window.open(url, "_blank", "noopener,noreferrer"), []);
  const { estado, tentativa, aoReceberMensagem, reiniciar, centralizar } = useMapaBridge({
    postos, usuario, enviarBruto, onSelecionarPosto, onRegiaoMudou, onAbrirLink: abrirLink,
  });
  useImperativeHandle(ref, () => ({ centralizar }), [centralizar]);

  useEffect(() => {
    const alvo = elemento.current;
    if (!alvo) return;
    let cancelado = false;
    let removerMapa: (() => void) | undefined;
    let mensagem: ((e: { source?: object; data?: unknown }) => void) | undefined;
    const origemLocal = {};
    const removerListeners: (() => void)[] = [];
    const canal = { receber: (json: string) => mensagem?.({ source: origemLocal, data: json }) };
    adaptador.current = canal;
    const janela: JanelaMapa = {
      parent: origemLocal,
      ReactNativeWebView: { postMessage: (json) => { if (!cancelado) aoReceberMensagem(json); } },
      addEventListener(tipo, callback) {
        if (tipo === "message") { mensagem = callback; return; }
        const ouvir = () => callback({});
        window.addEventListener(tipo, ouvir);
        removerListeners.push(() => window.removeEventListener(tipo, ouvir));
        if (tipo === "resize" && typeof ResizeObserver !== "undefined") {
          const observar = new ResizeObserver(ouvir);
          observar.observe(alvo);
          removerListeners.push(() => observar.disconnect());
        }
      },
    };
    const documento: DocumentoMapa = {
      getElementById: () => alvo,
      createElement: document.createElement.bind(document),
      addEventListener(tipo, callback, capture) {
        alvo.addEventListener(tipo, callback, capture);
        removerListeners.push(() => alvo.removeEventListener(tipo, callback, capture));
      },
    };
    void import("leaflet").then((L) => {
      if (cancelado) return;
      const mapa = iniciarMapa(L, janela, documento, CONFIG_MAPA);
      removerMapa = mapa?.remover;
    }).catch(() => {
      if (!cancelado) aoReceberMensagem(JSON.stringify({ tipo: "erro", motivo: "leaflet_indisponivel" }));
    });
    return () => {
      cancelado = true;
      mensagem = undefined;
      if (adaptador.current === canal) adaptador.current = null;
      removerListeners.forEach((remover) => remover());
      removerMapa?.();
    };
  }, [tentativa, aoReceberMensagem]);

  return (
    <View style={styles.container}>
      <div ref={elemento} role="region" aria-label="Mapa de postos" style={{ width: "100%", height: "100%" }} />
      {estado === "carregando" && (
        <View style={[styles.overlay, { pointerEvents: "none" }]}><ActivityIndicator size="large" /></View>
      )}
      {estado === "erro" && (
        <View style={styles.overlay}>
          <Text style={styles.titulo}>Não foi possível carregar o mapa</Text>
          <Text>Verifique a conexão e tente novamente.</Text>
          <Pressable accessibilityRole="button" accessibilityLabel="Tentar carregar o mapa novamente"
            onPress={reiniciar} style={styles.botao}><Text>Tentar novamente</Text></Pressable>
        </View>
      )}
    </View>
  );
});
export default React.memo(MapaLeaflet);
const styles = StyleSheet.create({
  container: { flex: 1 },
  overlay: { position: "absolute", top: 0, right: 0, bottom: 0, left: 0, alignItems: "center", justifyContent: "center", padding: 20, gap: 12, backgroundColor: "#ffffffdd" },
  titulo: { fontWeight: "bold", fontSize: 18 },
  botao: { padding: 14, borderRadius: 10, backgroundColor: "#FFC400" },
});
