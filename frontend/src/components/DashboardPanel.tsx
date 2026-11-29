import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { Drive } from '../services/api';

type Data = { latest?: Record<string, any> | null; cleanup?: Record<string, any> | null } | null;
export function DashboardPanel({ data, drives, fmt }: { data: Data; drives: Drive[]; fmt: (n: number) => string }) {
  const drive = drives[0];
  const latest = data?.latest;
  const folders = Array.isArray(latest?.top_folders) ? latest.top_folders.slice(0, 10) : [];
  const files = Array.isArray(latest?.top_files) ? latest.top_files.slice(0, 10) : [];
  const cleanupBytes = Number(data?.cleanup?.estimated_bytes ?? 0);
  return <>
    <div className="metrics dashboard-metrics">
      <Metric title="Espace total · premier volume" value={drive ? fmt(drive.total) : '—'} detail={drive?.path ?? 'Aucun volume détecté'} />
      <Metric title="Utilisé" value={drive ? fmt(drive.used) : '—'} detail={drive ? `${drive.percent.toFixed(1)} %` : 'Donnée indisponible'} />
      <Metric title="Disponible" value={drive ? fmt(drive.free) : '—'} detail={drive ? `Volume ${drive.path}` : 'Donnée indisponible'} />
      <Metric title="Récupérable · estimation" value={fmt(cleanupBytes)} detail={data?.cleanup ? `${Number(data.cleanup.count ?? 0)} candidat(s) autorisé(s)` : 'Choisissez un dossier pour estimer'} />
    </div>
    {latest ? <>
      <section className="panel">
        <div className="panel-head"><div><h2>Dernière analyse enregistrée</h2><p>{latest.root} · {latest.stored_at ? new Date(Number(latest.stored_at) * 1000).toLocaleString() : 'date indisponible'}</p></div></div>
        <div className="metrics">
          <Metric title="FICHIERS ANALYSÉS" value={Number(latest.files ?? 0).toLocaleString()} detail={`${Number(latest.errors ?? 0)} erreur(s) d’accès`} />
          <Metric title="DOSSIERS PARCOURUS" value={Number(latest.folders ?? 0).toLocaleString()} detail="Résultat réel du scan" />
          <Metric title="TAILLE ANALYSÉE" value={fmt(Number(latest.bytes ?? 0))} detail="Somme des fichiers accessibles" />
          <Metric title="ÉTAT DU SCAN" value={latest.cancelled ? 'Annulé' : 'Terminé'} detail="Historique local SQLite" />
        </div>
      </section>
      <div className="dashboard-grid">
        <section className="panel"><div className="panel-head"><div><h2>Top 10 dossiers volumineux</h2><p>Données réelles du dernier scan</p></div></div>
          {folders.length ? <div style={{ width: '100%', height: 270 }}><ResponsiveContainer><BarChart data={folders} layout="vertical" margin={{ left: 12, right: 22 }}><CartesianGrid strokeDasharray="3 3" stroke="#2a3443"/><XAxis type="number" tickFormatter={v => fmt(Number(v))}/><YAxis type="category" dataKey="name" width={125}/><Tooltip formatter={v => fmt(Number(v))}/><Bar dataKey="size" name="Octets" fill="#728df7" radius={[0, 4, 4, 0]}/></BarChart></ResponsiveContainer></div> : <p>Aucun dossier disponible dans le dernier scan.</p>}
        </section>
        <section className="panel"><div className="panel-head"><div><h2>Top 10 fichiers volumineux</h2><p>{latest.root}</p></div></div>
          {files.length ? <div className="record-list">{files.map((f: any, i: number) => <div className="record-row" key={f.path ?? i}><span className="record-main"><b>{f.name}</b><small>{f.path}</small></span><span className="record-meta">{fmt(Number(f.size ?? 0))}</span></div>)}</div> : <p>Aucun fichier disponible dans le dernier scan.</p>}
        </section>
      </div>
    </> : <section className="panel"><h2>Dernière analyse</h2><p>{drives.length ? 'Les capacités affichées sont mesurées sur les volumes détectés. Choisissez un dossier et terminez un scan pour obtenir les statistiques et classements réels.' : 'Aucun volume détecté ou aucune analyse enregistrée.'}</p></section>}
  </>;
}
function Metric({ title, value, detail }: { title: string; value: string; detail: string }) {
  return <div className="metric"><div className="metric-label">{title}</div><b>{value}</b><small>{detail}</small></div>;
}
