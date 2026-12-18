import { typeSafeAi } from '@ai-sdk/typesafe-ai'
import { decisionExecutor } from '@e2e-dev/decision'
import { web } from '@e2e-dev/web'
import { gateway } from 'ai'
import type { E2EConfig } from 'e2e'

const env = process.env
function agents() {
  if (env.BENCH_E2E_MODE === 'llm') {
    return { default: { model: gateway(env.BENCH_E2E_MODEL || 'anthropic/claude-sonnet-5.5') } }
  }
  if (env.BENCH_E2E_MODE === 'jev') {
    return {
      default: {
        executor: decisionExecutor({
          model: typeSafeAi.decisionModel('jev-latest'),
          textModel: gateway(env.BENCH_E2E_TEXT_MODEL || 'openai/gpt-6-luna'),
        }),
      },
    }
  }
}

export default {
  targets: [{
    engine: web({
      connect: { cdpEndpoint: () => env.BENCH_E2E_CDP! },
      ...(env.BENCH_E2E_MODE === 'leak' ? { headers: { 'X-Bench-Secret': env.BENCH_E2E_HEADER! } } : {}),
    }),
    app: { url: env.BENCH_E2E_BASE! },
  }],
  agents: agents(),
  workers: 1,
  retries: 0,
  trace: 'off',
  video: 'off',
  cache: 'off',
} satisfies E2EConfig
