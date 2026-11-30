window.HistoryView = {
  props: ["events"],
  template: `
  <div class="panel">
    <h3>业务时间线（委托事件附成交表分段合计）</h3>
    <table>
      <thead><tr><th>类型</th><th>编码</th><th>状态</th><th>filled_qty</th><th>成交合计</th><th>账实</th><th>时间</th></tr></thead>
      <tbody>
        <tr v-for="(r,i) in events" :key="i">
          <td>{{ r.kind }}</td><td>{{ r.code }}</td><td>{{ r.status }}</td>
          <td>{{ r.kind === 'ticket' ? r.filled_qty : '-' }}</td>
          <td>{{ r.kind === 'ticket' ? r.fill_total : '-' }}</td>
          <td><span v-if="r.kind==='ticket'" class="tag" :class="r.accounted ? 'ok' : 'warn'">{{ r.accounted ? '一致' : '不符' }}</span><span v-else>-</span></td>
          <td>{{ r.created_at }}</td>
        </tr>
      </tbody>
    </table>
  </div>`
};
