var DT_LANG_CN = {
    processing: "加载中...",
    search: "搜索:",
    lengthMenu: "每页 _MENU_ 条",
    info: "显示第 _START_ 至 _END_ 条，共 _TOTAL_ 条",
    infoEmpty: "暂无记录",
    infoFiltered: "(从 _MAX_ 条中筛选)",
    paginate: {
        first: "首页",
        previous: "上一页",
        next: "下一页",
        last: "末页"
    },
    zeroRecords: "没有找到匹配的记录",
};

var RISK_LEVEL_MAP = {low:'success', medium:'warning', high:'danger', critical:'dark'};
var RISK_LEVEL_LABEL = {low:'低风险', medium:'中风险', high:'高风险', critical:'极高风险'};

function renderRiskLevel(data) {
    if (!data) return '-';
    return '<span class="badge bg-' + RISK_LEVEL_MAP[data] + '">' + RISK_LEVEL_LABEL[data] + '</span>';
}

function renderPrediction(data) {
    if (data === 'sensitive') return '<span class="badge bg-danger">敏感</span>';
    if (data === 'normal') return '<span class="badge bg-success">正常</span>';
    return '<span class="badge bg-secondary">未知</span>';
}
