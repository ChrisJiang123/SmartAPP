# 修改后先看完整影像

从[本机进度](../progress.md)找到 Windows 试用包。下面的合成项目画面在本机 `out/installed/`。输入数字只用于这组资料。

| 操作 | 检查画面 |
|---|---|
| “比较两期影像，第 2 波段，阈值 5” | `integer-history-selected.png` 直接看见左上角的变化，滑杆显示完整改后图。 |
| 将滑杆推到只显示改前图的一端 | `integer-history-before.png` 图头显示旧版的波段，注明修改将应用的版本。 |
| 此时说“阈值改成 9”，再撤销、重做 | `integer-after-redo.png` 当前版本仍用第 2 层，重做后显示完整新图。 |
| 修改植被指数图标题，查看改前版本 | `index-previous-title.png` 图头显示当时的标题和波段。 |

改动前，滑杆停在正中时，旧图会挡住这组影像唯一的变化。改动后，拖动滑杆仍能看到两版，并分别核对参数。只看改前图不会切换正在编辑的版本。要回到旧版本继续修改，可以说“撤销”。地块图仍保留原先的分屏位置。按版本取回的影像与保存的摘要一致。

对照见 `tests/test_current_raster_view.py`、`tests/test_comparison_history.py` 与 `tests/desktop.mjs`。安装版同题对照在试用页 `index.html`。本轮未加入逐处接受、评论或局部撤回。预览抽样可能漏掉小区域，请核对导出文件。下一步复查修改位置的短时提示。首页试用和迁移规则见[待决定事项](../questions.md)。
