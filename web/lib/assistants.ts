// How each assistant is told about Twiggy. `config` is what people copy.
type Assistant = {
  name: string;
  how: string;
  config: (url: string, token: string) => string;
};

const json = (value: unknown) => JSON.stringify(value, null, 2);

export const ASSISTANTS: Assistant[] = [
  {
    name: "Claude Desktop",
    how: "Open Settings, Developer, Edit Config. Put this in the file, then restart Claude.",
    // Claude Desktop starts local programs, and mcp-remote is one that passes
    // everything on to a web address. The header sits in "env" because spaces
    // in "args" get lost on Windows.
    config: (url, token) =>
      json({
        mcpServers: {
          twiggy: {
            command: "npx",
            args: [
              "-y",
              "mcp-remote",
              url,
              "--header",
              "Authorization:$" + "{TWIGGY_AUTH}",
            ],
            env: { TWIGGY_AUTH: `Bearer ${token}` },
          },
        },
      }),
  },
  {
    name: "Claude Code",
    how: "Run this once in a terminal.",
    config: (url, token) =>
      `claude mcp add --transport http twiggy ${url} --header "Authorization: Bearer ${token}"`,
  },
  {
    name: "Cursor",
    how: "Put this in the file .cursor/mcp.json in your home folder.",
    config: (url, token) =>
      json({
        mcpServers: {
          twiggy: { url, headers: { Authorization: `Bearer ${token}` } },
        },
      }),
  },
  {
    name: "MCP Inspector",
    how: "Run this in a terminal. It opens a page where you can try every tool.",
    config: (url, token) =>
      `npx @modelcontextprotocol/inspector --server-url ${url} --transport http --header "Authorization: Bearer ${token}"`,
  },
];
