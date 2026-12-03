import type * as Leaflet from "leaflet";
import type { CONFIG_MAPA } from "./mapaHtml";

type Evento = { source?: object; data?: unknown };
export interface JanelaMapa {
  ReactNativeWebView: { postMessage: (json: string) => void };
  parent: object;
  onerror?: (erro: unknown) => void;
  addEventListener: (tipo: string, callback: (e: Evento) => void) => void;
}
export interface DocumentoMapa {
  getElementById: (id: string) => HTMLElement | null;
  createElement: Document["createElement"];
  addEventListener: (tipo: string, callback: EventListener, capture?: boolean) => void;
}
export default function iniciarMapa(
  L: typeof Leaflet, janela: JanelaMapa, documento: DocumentoMapa, config: typeof CONFIG_MAPA,
): { remover: () => void } | undefined;
