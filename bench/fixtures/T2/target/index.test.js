const test = require('node:test');
const assert = require('node:assert');
const { slug, sum } = require('./index');
test('slug', () => assert.strictEqual(slug('Hello World'), 'hello-world'));
test('sum', () => assert.strictEqual(sum([1, 2, 3]), 6));
