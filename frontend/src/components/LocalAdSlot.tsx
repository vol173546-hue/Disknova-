import { useEffect, useState } from 'react';
import { ArrowRight, ShieldCheck } from 'lucide-react';

// Offline-only campaign cards: no remote SDK, script, image, or request.
const localAds = [
  { title: 'Une vue claire de vos fichiers', body: 'Lancez un scan local pour repérer les dossiers et fichiers les plus volumineux.', action: 'Ouvrir le scanner', target: 'Scanner' },
  { title: 'Avant de libérer de l’espace', body: 'Examinez les groupes SHA-256 et gardez toujours au moins une copie vérifiée.', action: 'Vérifier les doublons', target: 'Doublons' },
  { title: 'Suivez l’évolution du stockage', body: 'Les instantanés locaux aident à afficher des tendances lorsque suffisamment de données existent.', action: 'Voir l’historique', target: 'Historique' },
];

export function LocalAdSlot({ onNavigate }: { onNavigate: (page: string) => void }) {
  const [index, setIndex] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setIndex(value => (value + 1) % localAds.length), 9000);
    return () => window.clearInterval(timer);
  }, []);
  const ad = localAds[index];
  return <section className="rail-card accent local-ad" aria-label="Carte locale DiskNova">
    <div className="rail-symbol"><ShieldCheck size={17} /></div>
    <small className="local-ad-label">CONSEIL DISKNOVA · HORS LIGNE</small>
    <b key={ad.title} className="local-ad-title">{ad.title}</b>
    <p key={`${ad.title}-body`} className="local-ad-body">{ad.body}</p>
    <button onClick={() => onNavigate(ad.target)}>{ad.action}<ArrowRight size={13} /></button>
    <div className="local-ad-dots" aria-label={`Carte ${index + 1} sur ${localAds.length}`}>
      {localAds.map((item, i) => <button key={item.title} aria-label={`Afficher la carte ${i + 1}`} aria-current={index === i} onClick={() => setIndex(i)} />)}
    </div>
  </section>;
}
