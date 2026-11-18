import { useEffect, useRef, useState, type PointerEvent } from "react";
import SingsingCharacter from "./SingsingCharacter";

type Message = { role: "user" | "assistant"; content: string };
type Position = { left: number; top: number };
type Drag = { pointerId: number; x: number; y: number; left: number; top: number };

type Props = {
  messages: Message[];
  question: string;
  answering: boolean;
  onQuestionChange: (value: string) => void;
  onSend: () => void;
  onClose: () => void;
  onOpenFull: () => void;
};

export default function FloatingChat({ messages, question, answering, onQuestionChange, onSend, onClose, onOpenFull }: Props) {
  const root = useRef<HTMLDivElement>(null);
  const history = useRef<HTMLDivElement>(null);
  const drag = useRef<Drag | null>(null);
  const [position, setPosition] = useState<Position | null>(null);

  useEffect(() => { if (history.current) history.current.scrollTop = history.current.scrollHeight; }, [messages, answering]);
  useEffect(() => {
    const keepVisible = () => setPosition((current) => current && root.current ? {
      left: Math.max(8, Math.min(current.left, window.innerWidth - root.current.offsetWidth - 8)),
      top: Math.max(8, Math.min(current.top, window.innerHeight - root.current.offsetHeight - 8)),
    } : current);
    window.addEventListener("resize", keepVisible);
    return () => window.removeEventListener("resize", keepVisible);
  }, []);

  function startDrag(event: PointerEvent<HTMLDivElement>) {
    if ((event.target as HTMLElement).closest("button") || !root.current) return;
    const rect = root.current.getBoundingClientRect();
    drag.current = { pointerId: event.pointerId, x: event.clientX, y: event.clientY, left: rect.left, top: rect.top };
    setPosition({ left: rect.left, top: rect.top });
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function moveDrag(event: PointerEvent<HTMLDivElement>) {
    const active = drag.current;
    if (!active || active.pointerId !== event.pointerId || !root.current) return;
    setPosition({
      left: Math.max(8, Math.min(active.left + event.clientX - active.x, window.innerWidth - root.current.offsetWidth - 8)),
      top: Math.max(8, Math.min(active.top + event.clientY - active.y, window.innerHeight - root.current.offsetHeight - 8)),
    });
  }

  function stopDrag(event: PointerEvent<HTMLDivElement>) {
    if (drag.current?.pointerId !== event.pointerId) return;
    drag.current = null;
    if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
  }

  const characterState = answering ? "thinking" : messages.length > 1 && messages[messages.length - 1]?.role === "assistant" ? "done" : "main";
  return <div ref={root} className="floating-chat" role="dialog" aria-label="싱싱도사 채팅창"
    style={position ? { left: position.left, top: position.top, right: "auto", bottom: "auto" } : undefined}>
    <div className="floating-chat__header" onPointerDown={startDrag} onPointerMove={moveDrag} onPointerUp={stopDrag} onPointerCancel={stopDrag}>
      <div className="floating-chat__identity"><SingsingCharacter variant={characterState} /><div><strong>싱싱도사</strong><small>여기를 잡고 창을 옮길 수 있소</small></div></div>
      <div className="floating-chat__actions"><button type="button" onClick={onOpenFull} aria-label="전체 챗봇 화면 열기">↗</button><button type="button" onClick={onClose} aria-label="채팅창 닫기">×</button></div>
    </div>
    <div className="floating-chat__messages" ref={history} aria-live="polite">
      {messages.filter((message) => message.content || message.role !== "assistant").map((message, index) => <div key={index} className={`chat-message chat-message--${message.role}`}><p>{message.content}</p></div>)}
      {answering && !messages[messages.length - 1]?.content && <div className="chat-message chat-message--assistant"><p>답변을 기다리는 중이오…</p></div>}
    </div>
    <form className="floating-chat__input" onSubmit={(event) => { event.preventDefault(); onSend(); }}>
      <input value={question} onChange={(event) => onQuestionChange(event.target.value)} placeholder="분석 결과를 물어보시오" aria-label="싱싱도사에게 질문" />
      <button type="submit" disabled={answering || !question.trim()} aria-label="질문 보내기">➤</button>
    </form>
  </div>;
}
