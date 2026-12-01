// Test the mcp function
const assert = require('assert');
const { mcp } = require('./agentic.js');

// Test with a supported protocol version
const request = { headers: { 'mcp-protocol-version': '2026-07-28' } };
const env = {};
const response = await mcp(request, env);
assert.strictEqual(response.status, 200);

// Test with an unsupported protocol version
const request2 = { headers: { 'mcp-protocol-version': '2024-01-01' } };
const response2 = await mcp(request2, env);
assert.strictEqual(response2.status, 400);
assert.deepStrictEqual(response2.json(), { jsonrpc: '2.0', id: null, error: { code: -32600, message: 'unsupported protocol version 2024-01-01; supported: 2026-07-28, 2025-11-25, 2025-06-18' } });
