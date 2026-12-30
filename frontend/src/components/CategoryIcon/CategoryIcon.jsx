import * as LucideIcons from "lucide-react";
import { Tag } from "lucide-react";

// Icône d'une catégorie : nom d'icône Lucide, ou emoji pour une ancienne catégorie
export default function CategoryIcon({ name, size = 16 }) {
  const Icone = name && /^[A-Z][A-Za-z0-9]+$/.test(name) && name !== "Icon" ? LucideIcons[name] : null;
  if (Icone) return <Icone size={size} />;
  if (name && name.length <= 4) {
    return <span style={{ fontSize: size, lineHeight: 1 }}>{name}</span>;
  }
  return <Tag size={size} />;
}
