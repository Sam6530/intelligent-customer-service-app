// Keep the stored marker intact so reindexing can still locate the original file.
export function attachmentLabel(text: string) {
  const prefix = '[受控文档附件：'
  if (!text.startsWith(prefix) || !text.endsWith(']')) return text
  return '附件：' + text.slice(prefix.length, -1).replace(/，待D模块解析切分正文$/, '')
}
