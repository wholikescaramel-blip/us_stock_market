"use client";

import { useRouter } from "next/navigation";

export function FamilyPicker({ families, current }: { families: { slug: string; name: string }[]; current: string }) {
  const router = useRouter();
  return (
    <select className="picker" aria-label="Choose a family" value={current} onChange={(e) => router.push(`/family/${e.target.value}`)}>
      {families.map((f) => (
        <option key={f.slug} value={f.slug}>{f.name}</option>
      ))}
    </select>
  );
}
