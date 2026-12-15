# Home Connect Local（博西 / 西门子国行洗碗机增强版）

本项目基于 [chris-mc1/homeconnect_local_hass](https://github.com/chris-mc1/homeconnect_local_hass) 进行二次开发，通过**局域网本地 WebSocket（TLS-PSK）**直接连接博世（Bosch）、西门子（Siemens）、Neff 等支持 Home Connect（晶御智能）的家电。

相比 Home Connect 云端公开 API 集成，本地直连具有以下优势：
- **突破云端公开 API 限制**：可直接读写云端公开 API 拒绝修改的本地固件选项（如**晶蕾存储**、**蒸汽去污**、**原生智能预约托管**等）。
- **无云端限流、毫秒级同步**：不受博西云端每日 1000 次 API 调用限流影响，状态实时推送。
- **与官方「晶御智能」App 互不冲突**：局域网本地通道与云端通道并行工作，在 HA、手机 App 和机身面板上的操作实时双向同步。

---

## 本分支定制增强功能

针对博西 / 西门子国行洗碗机（实测机型：`Siemens SJ45ZB11MC`）做了如下增强：

### 1. 完整的 6 大附加程序开关与中文命名
- **晶蕾存储**（`Dishcare.Dishwasher.Option.StorageFunction`）：支持直接开关控制，并新增**晶蕾存储剩余时间**与**晶蕾存储运行中**状态传感器。
  - **默认关闭策略**：在 HA 中打开洗碗机电源或切换程序后，自动将「晶蕾存储」设为关闭；若某次需要使用，选完程序后再手动打开开关即可保留。
- **蒸汽去污**（`Dishcare.Dishwasher.Option.Pretreatment`）
- **晶蕾除菌**（`Dishcare.Dishwasher.Option.HygienePlus`）
- **晶蕾烘干**（`Dishcare.Dishwasher.Option.BrillianceDry`）
- **轻载模式**（`Dishcare.Dishwasher.Option.HalfLoad`）
- **加速省时**（`Dishcare.Dishwasher.Option.VarioSpeedPlus`）

### 2. 5 档「预约启动」下拉选择（默认智能预约托管）
- 提供 5 个常用预设选项，**常驻可选**（关机/待机状态下也可提前选择）：
  - **智能预约托管**（默认）：根据配置的谷电/目标时段自动换算 `StartInRelative` 延迟秒数；若当前已处于目标时段内则立即启动。
  - **立即启动**：不延迟立即开始运行。
  - **1小时后** / **2小时后** / **4小时后**：固定延迟 `3600` / `7200` / `14400` 秒。
- 点击「启动」按钮（或调用 `homeconnect_ws.start_program` 服务）时自动按当前时刻重算最新延迟秒数并下发，避免提前选好预约导致时间漂移；程序结束后自动复位。
- 同时独立暴露洗碗机固件原生的 **智能预约托管(原生)**（`SmartStartEnabled`）和 **自动智能预约托管**（`AutoSmartStartEnabled`）开关。

### 3. 程序持续时间与能耗展示
- 新增 **`程序持续时间`** 传感器：直接显示 `H:MM` 格式（如 `1:50`），附带 `seconds`、`minutes`、`formatted`（如 `1小时50分钟`）、`program_key`、`is_cached` 属性；切换程序或开关任意附加功能后实时更新。
- 将 **`用电量`**（`EnergyForecast`）和 **`用水量`**（`WaterForecast`）从「诊断」调整至主「传感器」区域，与「程序持续时间」并排显示。

---

## 安装方式

### 方式一：通过 HACS 安装（推荐）

> **注意**：本仓库在 `hacs.json` 中启用了 `zip_release: true`，首次通过 HACS 安装前请确认仓库的 [Releases](https://github.com/FpTeXb/homeconnect_local_hass/releases) 中已发布至少一个包含 `homeconnect_ws.zip` 的版本。

1. 在 Home Assistant 中打开 **HACS** → 右上角菜单 → **自定义存储库（Custom repositories）**。
2. 添加仓库地址：`https://github.com/FpTeXb/homeconnect_local_hass`，类别选择 **集成（Integration）**。
3. 点击下方快捷按钮或在 HACS 中搜索 **Home Connect Local** 并下载安装：

   [![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?repository=homeconnect_local_hass&owner=FpTeXb)

4. 重启 Home Assistant。

### 方式二：手动安装 / 覆盖更新

1. 下载本仓库，将 `custom_components/homeconnect_ws` 整个目录复制到 Home Assistant 的 `/config/custom_components/homeconnect_ws/`。
2. 若为覆盖更新，建议顺手删除 `/config/custom_components/homeconnect_ws/` 中的 `__pycache__` 目录（**不要删除** `/config/.storage/homeconnect_ws/` 中的设备密钥文件）。
3. 重启 Home Assistant 并强刷浏览器缓存（`Ctrl + F5`）。

---

## 配置步骤

### 1. 导出设备本地 Profile 文件（ZIP）

使用开源工具 [bruestel/homeconnect-profile-downloader](https://github.com/bruestel/homeconnect-profile-downloader/releases) 导出你的家电本地加密密钥与功能描述文件：

1. 下载并运行对应系统的工具程序。
2. **Region（地区）**：中国大陆账号（晶御智能）务必选择 **`Greater China`**。
3. **Target（导出格式）**：选择 **`openHAB`** 或 **`homeconnect-local-hass`**。
4. 使用你的 Home Connect / SingleKey ID 账号登录授权，点击抓取并保存生成的 `.zip` 文件。

> **安全提示**：导出的 `.zip` 文件包含设备本地通信密钥，请妥善保存在本地，切勿上传到公开仓库或分享给他人。

### 2. 在 Home Assistant 中添加设备

1. 建议先在路由器中为洗碗机绑定**静态局域网 IP**。
2. 在 HA 进入 **设置 → 设备与服务 → 添加集成**，搜索 **Home Connect Local**（或点击下方按钮）：

   [![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=homeconnect_ws)

3. 上传第一步导出的 `.zip` Profile 文件。
4. 选择要添加的家电；若自动发现未连接成功，手动输入家电的局域网 IP 地址即可。

### 3. 配置「智能预约托管」时间窗（可选）

进入 **设置 → 设备与服务 → Home Connect Local → 配置**：
- **智能预约托管开始时间 (HH:MM)**：默认 `22:00`（如夜间谷电开始时间）
- **智能预约托管结束时间 (HH:MM)**：默认 `06:00`（若当前已在该时段内，选「智能预约托管」并启动时延迟为 0 立即开始）

支持三种时段模式：
- **跨夜谷电窗口**：如 `22:00` ~ `06:00`
- **白天光伏窗口**：如 `10:00` ~ `15:00`
- **固定单点时刻**：起止填相同时间（如均为 `23:00`），始终预约到下一个该时刻

---

## 常见问题

- **会和手机「晶御智能」App 冲突吗？**  
  不会。两者可以同时使用，状态双向实时同步。注意不要在路由器中屏蔽洗碗机的外网访问，否则手机 App 远程访问会离线。
- **什么时候需要重新导出 ZIP 密钥？**  
  正常关机、断电或重启路由器都不会影响本地密钥；只有当你把设备从官方 App 解绑并重新配网（重置 Wi-Fi）后，才需要重新导出一次 Profile ZIP。
- **开启调试日志**：可在 HA 集成详情页点击「启用调试日志」，或在 `configuration.yaml` 中添加：
  ```yaml
  logger:
    logs:
      custom_components.homeconnect_ws: debug
      homeconnect_ws: debug
      homeconnect_websocket: debug
  ```

---

## 致谢

- 上游项目：[chris-mc1/homeconnect_local_hass](https://github.com/chris-mc1/homeconnect_local_hass)
- Profile 导出工具：[bruestel/homeconnect-profile-downloader](https://github.com/bruestel/homeconnect-profile-downloader)
