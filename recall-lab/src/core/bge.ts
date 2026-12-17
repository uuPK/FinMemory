import { readFileSync } from 'node:fs'
import { InferenceSession, Tensor } from 'onnxruntime-node'
import { describe, dot, type Fact, type Vector } from './types.ts'

import { Tokenizer } from '@huggingface/tokenizers'

const config = JSON.parse(readFileSync('models/tokenizer_config.json', 'utf8'))
const tokenizer = new Tokenizer(JSON.parse(readFileSync('models/tokenizer.json', 'utf8')), config)
export function tokenize(text: string) {
  return tokenizer.encode(text, { add_special_tokens: false }).ids
}
export function modelTokens(text: string) {
  const ids = tokenizer.encode(text, { add_special_tokens: true }).ids
  // Preserve the final [SEP] when a long sequence is truncated.
  return ids.length <= config.model_max_length
    ? ids
    : [...ids.slice(0, config.model_max_length - 1), ids.at(-1)!]
}
export async function loadBge() {
  const session = await InferenceSession.create('models/model_quantized.onnx', { intraOpNumThreads: 2 })
  async function encode(text: string): Promise<Vector> {
    const tokens = modelTokens(text)
    const tensor = (xs: number[]) => new Tensor('int64', BigInt64Array.from(xs, BigInt), [1, xs.length])
    const { last_hidden_state: out } = await session.run({
      input_ids: tensor(tokens),
      attention_mask: tensor(tokens.map(() => 1)),
      token_type_ids: tensor(tokens.map(() => 0)),
    })
    const cls = Array.from((out.data as Float32Array).slice(0, out.dims[2]))
    const n = Math.sqrt(dot(cls, cls))
    if (!Number.isFinite(n) || n === 0) throw Error('无效 BGE 输出')
    return cls.map((x) => x / n)
  }
  const documents = new Map<string, Vector>()
  return {
    async index(rows: Fact[]) {
      for (const f of rows) if (!f.deleted) documents.set(f.id, await encode(describe(f)))
    },
    document(f: Fact) {
      const vector = documents.get(f.id)
      if (!vector) throw Error('未索引 ' + f.id)
      return vector
    },
    query: (text: string) => encode('为这个句子生成表示以用于检索相关文章：' + text),
    close: () => session.release(),
  }
}
