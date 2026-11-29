type Operation = { id: number; created: number; action: string; path: string; bytes: number };
export function OperationLog({ items, fmt }: { items: Operation[]; fmt: (n: number) => string }) {
  return <section className="panel"><h2>Journal local des opérations</h2><p>Historique des éléments envoyés à la corbeille depuis DiskNova.</p>
    {items.length ? <div className="record-list">{items.map(item => <div className="record-row" key={item.id}><span className="record-main"><b>{item.action === 'duplicate' ? 'Doublon' : 'Nettoyage'} · {new Date(item.created * 1000).toLocaleString()}</b><small>{item.path}</small></span><span className="record-meta">{fmt(item.bytes)}</span></div>)}</div> : <p>Aucune opération enregistrée.</p>}
  </section>;
}
