import { productAsset } from "./productAssets";

export function productEmoji(name = "") {
  const value = name.toUpperCase();
  if (/BANANA|바나나/.test(value)) return "🍌";
  if (/CARROT|당근/.test(value)) return "🥕";
  if (/CUCUMBER|오이/.test(value)) return "🥒";
  if (/ORANGE|오렌지/.test(value)) return "🍊";
  if (/POTATO|감자/.test(value)) return "🥔";
  if (/APPLE|사과/.test(value)) return "🍎";
  if (/TOMATO|토마토/.test(value)) return "🍅";
  if (/MILK|우유/.test(value)) return "🥛";
  return "🥬";
}

export default function ProductIcon({ name, className = "" }: { name?: string; className?: string }) {
  const asset = productAsset(name);
  return <span className={`spec-product-icon ${className}`} aria-hidden="true">{asset ? <img src={asset.src} alt="" /> : productEmoji(name)}</span>;
}
