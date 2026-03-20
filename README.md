# PowerDesk-ImageTool-284x76

这是我为 300W 四路彩屏桌面电源固件写的一个小工具，用来把任意图片处理成设备可用的背景图。

GitHub 仓库：
https://github.com/zzqsld/PowerDesk-ImageTool-284x76

硬件项目参考：
https://oshwhub.com/eda_uahyxtbgs/165w-three-way-multi-protocol-fa

## 这个工具解决了什么问题

设备背景图对格式要求比较严格，手工处理容易踩坑。这个工具把关键约束都固化了：

- 输出像素固定为 284x76
- 输出格式固定为 JPG
- 目标文件大小不超过 6KB
- JPEG 使用 Baseline（非 progressive），尽量兼容嵌入式解码器

## 项目截图

- 程序界面：![menu](menu.png)
- 设备实拍：![real](real.jpg)

## 功能说明

- 手动加载图片
- 固定选区（284x76）并可拖动
- 实时预览最终导出图（预览即输出）
- 原图内容缩放（影响导出结果）
- 视图缩放和平移（方便找构图）
- 压缩算法：均衡(推荐) / 照片保真 / 线稿清晰 / 像素合并
- 质量优先度滑杆（体积与质量权衡）

## 使用

### 方式 1：源码运行

环境建议：Python 3.11 或更高稳定版本。

```bash
pip install -r requirements.txt
python img_to_esp_gui.py
```

操作流程：

1. 打开图片
2. 调整选区和缩放
3. 选择算法与质量优先度
4. 观察右侧实时预览
5. 导出 JPG

### 方式 2：直接运行 exe

在 Release 下载并运行：

- dist/PowerDesk-ImageTool-v1.0.0-win64.exe

适合不想安装 Python 的用户。

## 部署到设备

1. 用工具导出图片
2. 确认导出文件用于设备背景图路径
3. 上传到固件对应存储位置后重启或刷新界面

如果设备端仍显示黑色，优先检查：

- 文件是否确实为 JPG
- 文件大小是否在设备限制内
- 固件读取路径和文件名是否正确

## Release 建议内容

每次发布建议附带：

1. 可执行文件：dist/PowerDesk-ImageTool-v1.0.0-win64.exe
2. 更新说明：
  - 固定输出 284x76
  - 固定导出 JPG（Baseline）
  - 目标大小 <= 6KB

## License

本项目使用 Apache License 2.0，见 LICENSE。