// The API sends at least a ping every 15 seconds. After a longer silence the
// connection is gone, even if the browser has not noticed.
const LONGEST_SILENCE = 35_000;

// Reads server-sent events from a response, one at a time. EventSource can only
// make GET requests, and the chat is a POST.
export async function* readEvents(response: Response) {
  if (!response.body) return;
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const timer = setTimeout(() => reader.cancel(), LONGEST_SILENCE);
    // Null when the connection breaks, which ends the events as well.
    const chunk = await reader.read().catch(() => null);
    clearTimeout(timer);
    if (!chunk || chunk.done) return;
    buffer = (buffer + chunk.value).replaceAll("\r\n", "\n");
    // A blank line ends an event. What follows the last one is still arriving.
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const event = readBlock(block);
      if (event.data) yield { event: event.name, data: JSON.parse(event.data) };
    }
  }
}

function readBlock(block: string) {
  let name = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) name = line.slice(6).trim();
    if (line.startsWith("data:")) data.push(line.slice(5));
  }
  return { name, data: data.join("\n") };
}
