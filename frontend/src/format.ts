export function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" });
}

export function formatMinutes(total: number): string {
  const hours = Math.floor(total / 60);
  const minutes = total % 60;
  return hours ? `${hours}h ${minutes}m` : `${minutes}m`;
}

export function fullName(p: { first_name: string; last_name: string; username?: string }): string {
  return `${p.first_name} ${p.last_name}`.trim() || p.username || "";
}
