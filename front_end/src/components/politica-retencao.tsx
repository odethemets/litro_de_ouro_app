import { useConsultaConta } from "../hooks/useConsultaConta";
import { api } from "../services/API";
import { AppButton, Notice, Surface } from "./design";

type Politica = { imagens_dias: number; backups_dias: number; orfaos_dias: number; backups_minimos: number };
async function carregar(signal: AbortSignal): Promise<Politica> {
  const { data } = await api.get<Politica>("/politica-retencao", { signal });
  if (!data || ![data.imagens_dias, data.backups_dias, data.orfaos_dias].every(v => Number.isInteger(v) && v >= 7 && v <= 3650) ||
      !Number.isInteger(data.backups_minimos) || data.backups_minimos < 2 || data.backups_minimos > 100) throw new Error("Política inválida.");
  return data;
}

export function PoliticaRetencao() {
  const consulta = useConsultaConta(carregar);
  const p = consulta.dados;
  return <Surface>
    <Notice>Retenção de imagens e cópias</Notice>
    {consulta.erro ? <Notice error>Não foi possível consultar os prazos atuais.</Notice> : consulta.loading ? <Notice>Consultando prazos…</Notice> : p ? <>
      <Notice>Fotos de serviços: {p.imagens_dias} dias após a revisão. Fotos pendentes são preservadas até a decisão. Fotos de totens: {p.imagens_dias} dias após o envio.</Notice>
      <Notice>Imagens sem solicitação associada: {p.orfaos_dias} dias. Backups locais: {p.backups_dias} dias, preservando pelo menos {p.backups_minimos} cópias recentes por tipo.</Notice>
      <Notice>A remoção física depende da execução da limpeza. Fotos privadas expiradas deixam de ser acessíveis. O provedor pode manter versões e lixeira conforme seu próprio prazo.</Notice>
      <Notice>Recibos de preços permanecem até a exclusão da conta para evitar duplicações. O rascunho de um envio fica neste dispositivo até a confirmação ou exclusão da conta, sem senha, token ou localização do usuário.</Notice>
    </> : null}
    <AppButton secondary label="Atualizar prazos de retenção" onPress={consulta.atualizar} disabled={consulta.loading} />
  </Surface>;
}
