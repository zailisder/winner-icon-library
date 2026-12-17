/* Read-only lookup against a Git checkout. No server, network or build. */
'use strict'
const {parseArgs} = require('node:util')
const sdk = require('../winner-icons.js')
const catalog = require('../catalog.json')

function resolveChoice(options, input, commonAlias = false) {
  if (commonAlias && input === '通用' && options.some(row => row.id === 'common')) return 'common'
  const found = options.find(row => row.id === input) ||
    options.find(row => row.label === input || row.english === input)
  if (!found) throw Error('未找到项目或分类 ' + input)
  return found.id
}

function lookup() {
  const {values} = parseArgs({options: {
    kind:{type:'string'}, project:{type:'string',multiple:true}, category:{type:'string'},
    query:{type:'string'}, limit:{type:'string'}, scale:{type:'string'}
  }})
  values.kind ??= 'icon'
  if (values.scale !== undefined && !['1','2','4'].includes(values.scale)) {
    throw Error('scale 必须是 1、2 或 4')
  }
  const lib = sdk.fromCatalog(catalog)
  const filter = {
    kind:values.kind,
    projects:values.project?.map(value => resolveChoice(lib.projects({kind:values.kind}),value,true)),
    category:values.category && resolveChoice(lib.categories({kind:values.kind}),values.category),
    query:values.query,
    scale:values.scale === undefined ? undefined : Number(values.scale)
  }
  if (values.query === undefined) {
    return lib.navigation(filter).map(({categories,...project}) => ({
      ...project, categories:categories.map(({icons,images,...branch}) => branch)
    }))
  }
  const limit = Number(values.limit ?? 20)
  if (!Number.isSafeInteger(limit) || limit < 1) throw Error('limit 必须是正整数')
  const exact = values.query.trim().toLowerCase()
  const rank = icon => icon.name.toLowerCase() === exact ? 0 :
    icon.label?.toLowerCase() === exact ? 1 : 2
  return lib.list(filter).sort((a,b) => rank(a) - rank(b)).slice(0,limit)
}
try {
  console.log(JSON.stringify(lookup(), null, 2))
} catch (error) {
  console.error(error.message)
  process.exitCode = 1
}
