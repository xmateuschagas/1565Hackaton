export type NomeIcone = "photo_camera" | "location_on" | "mic" | "pause" | "send" | "search";

export default function Icone({ nome, className = "" }: { nome: NomeIcone; className?: string }) {
  return <span className={`icone ${className}`} aria-hidden="true">{nome}</span>;
}
