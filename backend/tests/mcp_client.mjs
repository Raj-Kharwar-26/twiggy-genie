import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js'
import Ajv from 'ajv'
import addFormats from 'ajv-formats'

const tokens = JSON.parse(readFileSync(0, 'utf8'))
const {tools} = JSON.parse(readFileSync(new URL('../../Twiggy_Genie_Documentation_Pack_v0.1/Twiggy_Genie_Documentation/tools.json', import.meta.url)))
const ajv = new Ajv({strictRequired: false, multipleOfPrecision: 8})
addFormats(ajv)
const validate = new Map(tools.map(t => [t.name, ajv.compile(t.outputSchema)]))
const clients = []
async function connect(token) {
  const client = new Client({name: 'twiggy-smoke', version: '1.0'})
  clients.push(client)
  await client.connect(new StreamableHTTPClientTransport(new URL('http://127.0.0.1:8000/mcp'), {
    requestInit: {headers: {Authorization: 'Bearer ' + token}}
  }))
  const listed = await client.listTools()
  assert.equal(listed.tools.length, 8)
  for (const tool of tools) {
    const actual = listed.tools.find(t => t.name === tool.name)
    assert.deepEqual(actual.inputSchema, tool.inputSchema)
    assert.deepEqual(actual.outputSchema, tool.outputSchema)
  }
  return async (name, args = {}, error) => {
    const result = await client.callTool({name, arguments: args})
    const data = result.structuredContent
    assert(validate.get(name)(data), name)
    assert(result.content[0].text)
    assert.equal(data.error?.code, error, name)
    assert.equal(result.isError, Boolean(error))
    return data
  }
}

try {
  let a = await connect(tokens[0])
  const b = await connect(tokens[1])
  await a('view_cart', {user_id: 'other'}, 'INVALID_ARGUMENT')
  assert((await a('search_restaurants')).restaurants.length)
  assert((await a('get_menu', {restaurant_id: 'R001'})).items.length)
  const cart = await a('add_to_cart', {dish_id: 'D0001'})
  await clients[0].close()
  a = await connect(tokens[0])
  const [own, other] = await Promise.all([a('view_cart'), b('view_cart')])
  assert.deepEqual(own, cart)
  assert.equal(other.items.length, 0)
  const args = {confirmation_id: (await a('preview_order')).confirmation_id}
  await b('place_order', args, 'CONFIRMATION_INVALID')
  const receipt = await a('place_order', args)
  await a('place_order', args, 'CONFIRMATION_ALREADY_USED')
  const id = {order_id: receipt.order_id}
  await b('track_order', id, 'RESOURCE_NOT_FOUND')
  await b('cancel_order', id, 'RESOURCE_NOT_FOUND')
  assert((await a('track_order', id)).timeline.length)
  assert.equal((await a('cancel_order', id)).status, 'CANCELLED')
  assert.equal((await a('track_order', id)).status, 'CANCELLED')
  console.log('JS SDK passed: all eight schemas and tools, reconnect, isolation, replay, cancellation')
} finally {
  await Promise.allSettled(clients.map(c => c.close()))
}
