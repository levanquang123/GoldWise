import assert from 'node:assert/strict'
import test from 'node:test'
import { parseTradeSentence } from '../src/tradeSentence.ts'

const today = '2026-11-29'
const products = [{
  id: 'sjc-hcm', name: 'Vàng miếng SJC 1L/10L/1KG', brand: 'SJC', gold_type: 'bar', region: 'TP. Hồ Chí Minh',
}]
const parse = (sentence: string) => parseTradeSentence(sentence, products, today)

test('fills a complete Vietnamese buy draft including yesterday and fees', () => {
  assert.deepEqual(parse('Hôm qua mua 2 chỉ SJC, 12 triệu một chỉ, phí 50 nghìn.'), {
    kind: 'BUY', productId: 'sjc-hcm', date: '2026-11-28', unit: 'chi',
    quantity: '2', price: '12000000', fee: '50000', questions: [],
  })
})

test('handles an explicit per-unit sale and no fee', () => {
  const result = parse('Bán 0,5 lượng SJC ngày 28/11/2026, 131.000.000 đ/lượng, không phí')
  assert.equal(result?.kind, 'SELL')
  assert.equal(result?.price, '131000000')
  assert.equal(result?.quantity, '0.5')
  assert.equal(result?.date, '2026-11-28')
  assert.equal(result?.fee, '0')
  assert.deepEqual(result?.questions, [])
})

test('asks for ambiguous price and missing fee instead of inserting values', () => {
  const result = parse('Mua 2 chỉ SJC giá 27 triệu')
  assert.equal(result?.price, '')
  assert.equal(result?.fee, '')
  assert.equal(result?.questions.length, 2)
})

test('converts clearly labelled totals only when the unit price is exact', () => {
  assert.equal(parse('Mua 2 chỉ SJC, tổng 27 triệu, phí 0')?.price, '13500000')
  assert.equal(parse('Mua 3 chỉ SJC, tổng 1 triệu, phí 0')?.price, '')
  assert.equal(parse('Mua 2 chỉ SJC, tổng 27 triệu gồm phí 0')?.price, '')
})

test('requires a correction for an unsupported product, location, date or mismatched price unit', () => {
  assert.equal(parse('Mua 2 chỉ nhẫn SJC 12 triệu/chỉ, không phí')?.productId, '')
  assert.equal(parse('Mua 2 chỉ PNJ Đà Nẵng 12 triệu/chỉ, không phí')?.productId, '')
  assert.equal(parse('Mua 2 chỉ SJC Hà Nội 12 triệu/chỉ, không phí')?.productId, '')
  assert.equal(parse('Mua 2 chỉ SJC 12 triệu/gram, không phí')?.price, '')
  assert.equal(parse('Mua 2 chỉ SJC ngày 31/02/2026 12 triệu/chỉ, không phí')?.date, '')
  assert.equal(parse('Mua 2 chỉ SJC ngày 30/11/2026 12 triệu/chỉ, không phí')?.date, '')
})

test('does not generate a record for queries, intentions or several trades', () => {
  assert.equal(parse('Tôi mua vàng bao nhiêu lần?'), null)
  assert.equal(parse('Tôi định mua 2 chỉ SJC'), null)
  assert.equal(parse('Mua 2 chỉ rồi bán 1 chỉ SJC'), null)
})

test('does not read a truncated amount or apply a negative fee', () => {
  assert.equal(parse('Mua 2 chỉ SJC 12tr5/chỉ, không phí')?.price, '')
  assert.equal(parse('Mua 2 chỉ SJC 12 triệu/chỉ, phí -50000')?.fee, '')
  assert.equal(parse('Mua 2 chỉ SJC giá 13.600 triệu/chỉ, không phí')?.price, '')
})
