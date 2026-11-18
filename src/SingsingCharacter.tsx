type Variant = "main" | "thinking" | "done";

const images: Record<Variant, string> = {
  main: "/characters/singsing-main.gif",
  thinking: "/characters/singsing-thinking.png",
  done: "/characters/singsing-done.png",
};

export default function SingsingCharacter({ variant = "main", className = "" }: { variant?: Variant; className?: string }) {
  return <img className={`singsing-character ${className}`} src={images[variant]} alt={variant === "thinking" ? "생각 중인 싱싱도사" : variant === "done" ? "분석을 마친 싱싱도사" : "싱싱도사"} draggable={false} />;
}
