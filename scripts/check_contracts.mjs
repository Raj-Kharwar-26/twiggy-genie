import Ajv from 'ajv'
import addFormats from 'ajv-formats'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const file = new URL('../Twiggy_Genie_Documentation_Pack_v0.1/Twiggy_Genie_Documentation/tools.json', import.meta.url)
const { tools } = JSON.parse(readFileSync(file, 'utf8'))
const ajv = new Ajv({strict: true, strictRequired: false})
addFormats(ajv)
const examples = {
  search_restaurants: { max_price: 300, veg_only: true },
  get_menu: { restaurant_id: 'R001' },
  add_to_cart: { dish_id: 'D0001', quantity: 1 },
  view_cart: {}, preview_order: {}, place_order: { confirmation_id: 'sample' },
  track_order: { order_id: '9945103c-2970-4ac5-a471-07feac276197' },
  cancel_order: { order_id: '9945103c-2970-4ac5-a471-07feac276197' }
}
assert.deepEqual(tools.map(t => t.name).sort(), Object.keys(examples).sort())
const check = {}
for (const {name, inputSchema, outputSchema} of tools) {
  const valid = check[name] = ajv.compile(inputSchema)
  const output = ajv.compile(outputSchema)
  assert(valid(examples[name]), name)
  assert(!valid({...examples[name], user_id: 'another'}))
  assert(!output({}))
  assert(output({error: {code: 'RESOURCE_NOT_FOUND', message: 'Unavailable', details: {}}}))
}
assert(check.search_restaurants({constraints: {max_spice: 0}}))
assert(!check.search_restaurants({constraints: {max_spice: 6}}))
assert(!check.place_order({}))
assert(!check.place_order({confirmation_id: 'sample', high_value_acknowledged: true}))
assert(!check.get_menu({restaurant_id: 'uuid'}))
const item = {dish_id: 'D0001'}
assert(check.add_to_cart({...item, operation: 'set', quantity: 2}))
assert(check.add_to_cart({...item, operation: 'remove'}))
assert(check.add_to_cart({...item, operation: 'replace', replace_dish_id: 'D0003'}))
for (const invalid of [{quantity: 0}, {operation: 'replace'}, {operation: 'set'}, {operation: 'remove', quantity: 1}])
  assert(!check.add_to_cart({...item, ...invalid}))
console.log('All eight schema pairs compiled. Input, error and cart operation checks passed.')
