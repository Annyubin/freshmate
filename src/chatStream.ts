export async function readChatStream(response: Response, onText: (text: string) => void): Promise<string> {
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error || `챗봇 요청이 실패했소 (${response.status}).`);
  }
  if (!response.body) throw new Error("답변 스트림을 열지 못했소.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let answer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      buffer = buffer.replace(/\r\n/g, "\n");
      let boundary = buffer.indexOf("\n\n");
      while (boundary >= 0) {
        const packet = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const event = packet.split("\n").find((line) => line.startsWith("event:"))?.slice(6).trim();
        const data = packet.split("\n").filter((line) => line.startsWith("data:")).map((line) => line.slice(5).trimStart()).join("\n");
        if (data) {
          const payload = JSON.parse(data);
          if (event === "error") throw new Error(payload.message || "답변을 받지 못했소.");
          if (event === "delta" && typeof payload.text === "string") {
            answer += payload.text;
            onText(answer);
          }
        }
        boundary = buffer.indexOf("\n\n");
      }
    }
  } finally {
    reader.releaseLock();
  }
  if (!answer.trim()) throw new Error("빈 답변을 받았소. 다시 물어보시오.");
  return answer;
}
