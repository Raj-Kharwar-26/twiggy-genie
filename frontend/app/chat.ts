import { Failure, type Chat, indexOfDish } from "./commerce";

type ChatEvent = {
  safety_hold?: boolean;
  selection?: "replace";
  event: string;
  sequence: number;
  conversation_id: string;
  tool: string;
  duration_ms: number;
  status: string;
  text: string;
  results: string[];
  prompt?: string;
  code: string;
  message: string;
};

export async function sendTurn(
  text: string,
  conversation: string | undefined,
  onEvent: (id: string, turn: Chat) => void,
) {
  const payload = JSON.stringify({
    conversation_id: conversation,
    message_id: crypto.randomUUID(),
    text,
  });
  // If the stream drops, retry only with the original message ID.
  for (let attempt = 0; attempt < 2; attempt++) {
    const turn: Chat = { query: text, answer: "", results: [], traces: [] };
    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "X-Twiggy": "web", "Content-Type": "application/json" },
        body: payload,
      });
      if (!response.ok || !response.body) {
        const error = (await response.json()).error;
        throw new Failure(
          response.status,
          error.code,
          error.message,
          error.details || {},
        );
      }
      const reader = response.body
        .pipeThrough(new TextDecoderStream())
        .getReader();
      let buffer = "",
        sequence = 0;
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += value;
        let boundary;
        while ((boundary = buffer.indexOf("\n\n")) !== -1) {
          const block = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          const line = block.split("\n").find((x) => x.startsWith("data: "));
          if (!line) continue;
          const e: ChatEvent = JSON.parse(line.slice(6));
          if (
            e.sequence !== ++sequence ||
            (conversation && conversation !== e.conversation_id)
          )
            throw Error("Unexpected chat response");
          conversation = e.conversation_id;
          if (e.event === "tool_end")
            turn.traces.push(
              e.tool.replaceAll("_", " ") +
                " · " +
                e.status +
                " · " +
                e.duration_ms +
                " ms",
            );
          if (e.event === "error") {
            turn.answer = e.message;
            turn.prompt = undefined;
          }
          if (e.event === "text_delta") {
            turn.answer += e.text;
            turn.results = e.results.map(indexOfDish);
            turn.prompt = e.prompt;
            turn.selection = e.selection;
            turn.safetyHold = e.safety_hold;
          }
          onEvent(conversation, { ...turn, traces: [...turn.traces] });
          if (e.event === "done") return turn;
        }
      }
    } catch (e) {
      if (e instanceof Failure || attempt) throw e;
    }
  }
  throw Error("Genie lost connection. Review your cart before trying again.");
}
