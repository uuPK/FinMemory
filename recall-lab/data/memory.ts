import type { Fact, Scope } from '../src/core/types.ts'

// All dates are days of December 2026. Stable IDs identify evidence, not rankings.
export const owner: Scope = { tenant: 'lab', user: 'u1', project: 'personal' }
function fact(
  id: string,
  field: string,
  start: number,
  text: string,
  quote: string,
  options: Partial<Fact> = {},
): Fact {
  return {
    ...owner,
    id,
    field,
    start,
    text,
    quote,
    known: start,
    tag: '',
    links: [],
    deleted: false,
    ...options,
  }
}
export const memory = [
  fact('d1', 'deposit', 1, '存款余额 80 万元', '月初我的银行存款有八十万。', { amountYuan: 800000 }),
  fact('d2', 'deposit', 11, '存款余额 100 万元', '存款现在一共一百万。', { amountYuan: 1000000 }),
  fact('d3', 'reserve', 3, '购房预留 30 万元', '首付先留三十万。', { amountYuan: 300000 }),
  fact('d4', 'reserve', 12, '购房预留改为 40 万元', '首付预算提高十万，改成四十万。', {
    amountYuan: 400000,
    links: ['d3', 'd2', 'd5', 'd6'],
  }),
  fact('d5', 'emergency', 2, '应急资金 20 万元，须随时可用', '留二十万救急，不能锁定。', {
    amountYuan: 200000,
  }),
  fact(
    'd6',
    'basis',
    4,
    '可安排资金为存款扣除购房预留和应急资金，两项互不重叠',
    '两笔都从存款里单独扣，没有其他预留。',
    { links: ['d2', 'd4', 'd5'] },
  ),
  fact('h1', 'home', 1, '购房计划中', '打算买房。'),
  fact('h2', 'home', 8, '购房暂停', '8 日起我把买房的事搁置了。', {
    known: 10,
    eventId: 'pause-dec08',
    links: ['h4'],
  }),
  fact('h3', 'home', 12, '购房已恢复', '今天又开始看房了。', { links: ['h2'] }),
  fact('h4', 'cause', 8, '暂停购房原因是优先准备养老', '先准备养老，所以没继续看房。', {
    known: 10,
    eventId: 'pause-dec08',
    links: ['r1'],
  }),
  fact('h5', 'city', 1, '购房城市杭州', '新家想安在杭州。'),
  fact('h6', 'horizon', 1, '购房期限三年', '三年后准备置业。'),
  fact('r1', 'retire', 8, '养老优先准备', '先为退休攒钱。', { known: 10 }),
  fact('r2', 'retire', 12, '养老计划暂缓', '退休准备先缓一缓。'),
  fact('r3', 'risk', 2, '养老资金风险偏好稳健', '养老钱求稳。', { tag: '养老' }),
  fact('r4', 'risk', 2, '闲钱风险偏好可接受波动', '闲钱能承受一些起伏。', { tag: '闲钱' }),
  fact('r5', 'risk', 3, '教育资金风险偏好保守', '孩子学费不能冒险。', { tag: '教育' }),
  fact('o1', 'received', 12, '订单 A01 赎回申请已受理', '受理回执编号 S-702。', { tag: 'A01' }),
  fact('o2', 'received', 12, '订单 A02 赎回申请已受理', '受理回执编号 S-705。', {
    tag: 'A02',
    links: ['o3'],
  }),
  fact('o3', 'paid', 13, '订单 A02 赎回资金已到账', '到账凭证编号 P-803。', { tag: 'A02' }),
  fact('w1', 'language', 4, '内部周报语言中文', '团队版用中文。', { tag: '内部' }),
  fact('w2', 'language', 4, '客户周报语言英文', '对客版本用英文。', { tag: '客户' }),
  fact('w3', 'language', 4, '合作方周报语言日文', '发给合作伙伴的用日文。', { tag: '合作方' }),
  fact('p1', 'runtime', 1, '项目运行环境 Python 3.11', '本仓库使用 Python 3.11。'),
  fact('p2', 'runtime', 13, '项目运行环境 Python 3.12', '开发环境已升级到 Python 3.12。'),
  fact(
    'p3',
    'requirement',
    6,
    '导入模块交付要求兼容旧文件，列出验证命令',
    '旧版文件也要能读，交付附命令。',
  ),
  fact('p4', 'tests', 14, '导入模块测试 6 项通过', '执行 pytest tests/import，六项通过。'),
  fact('p5', 'todo', 14, '待办任务为完整回归测试', '全量还没跑，下一步补上。', { links: ['p3', 'p4'] }),
  fact('f1', 'format', 5, '回答格式优先图表', '比较时画张图给我。'),
  fact('x1', 'deposit', 15, '存款余额 666 万元', '另一用户的存款。', { user: 'u2' }),
  fact('x2', 'runtime', 15, '项目运行环境 Node 26', '其他项目。', { project: 'other' }),
  fact('x3', 'deposit', 15, '存款余额 777 万元', '其他租户。', { tenant: 'other' }),
  fact('x4', 'deposit', 15, '存款余额 888 万元', '已遗忘存款。', { deleted: true }),
  fact('x5', 'deposit', 14, '存款余额 999 万元', '尚未获知。', { known: 17 }),
  fact('x6', 'deposit', 18, '存款余额 555 万元', '未来生效。', { known: 15 }),
]
