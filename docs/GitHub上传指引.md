# 《观鸟手账》GitHub 上传指引（零基础版）

> 目标：最后拿到一个这样的网址 —— `https://github.com/你的用户名/birdjournal`
> 把网址发给老师（并填进说明文档），源码这一项就算交了。

---

## 第 0 步：GitHub 到底是什么

GitHub 是一个网站（github.com），可以理解成**"代码的网盘 + 修改记录本"**。
老师要的不是"你会用 Git"，而是**一个能点开的链接**，点开能看到你的源码、每次改动的记录。

所以你要做的事只有三件：**注册账号 → 把源码传上去 → 复制链接**。

---

## 第 1 步：注册账号（约 5 分钟，只需一次）

1. 浏览器打开 <https://github.com>
2. 点右上角 **Sign up**
3. 依次填：
   - **Email**：QQ 邮箱、163 邮箱都可以
   - **Password**：至少 8 位，别用纯数字
   - **Username**：英文或数字，比如 `zuoyutong`。**这一段会出现在你的网址里**，想好再填（以后能改，但麻烦）
4. 邮箱会收到 6 位验证码，填进去 → 完成注册
5. 免费版完全够用，**任何页面让你升级付费都不用管，直接跳过**

注册完你的网址就是：`https://github.com/你的用户名`

---

## 第 2 步：把源码传上去（二选一）

### 方案 A：用 GitHub Desktop（推荐，能保留四轮提交记录）

说明文档里写了"提交记录完整，可看到四轮迭代"，用这个方法记录才在。

1. 打开 <https://desktop.github.com> 下载安装（Windows / Mac 都有，一直点下一步）
2. 打开软件 → **Sign in to GitHub.com** → 浏览器里点授权 → 回到软件
3. 把 `观鸟手账_源码_含git历史.zip` **右键解压**，得到一个 `birdjournal` 文件夹
   - ⚠️ 里面有隐藏文件夹 `.git`，**不要删、不要移动**，四轮提交记录全在里面
4. 软件左上角 **File** → **Add local repository…** → **Choose…** → 选中解压出来的 `birdjournal` 文件夹 → **Add repository**
5. 顶部会出现蓝色按钮 **Publish repository** → 点它
   - **Name** 填 `birdjournal`
   - **Description** 随便填，如 `观鸟手账 · 数智编程课程个人作品`
   - **取消勾选** `Keep this code private`（不取消老师打不开）
   - 点 **Publish repository**
6. 等进度条走完 → 菜单 **Repository** → **View on GitHub** → 浏览器打开的就是你的仓库，**复制地址栏那一整行**

### 方案 B：不装软件，网页上传（约 10 分钟，但只有一次提交记录）

适合"实在不想装软件"的情况。缺点是提交历史只有 1 条，四轮迭代看不出来，只能靠文档和视频说明。

1. 登录后点右上角 **+** → **New repository**
2. **Repository name** 填 `birdjournal` → 选 **Public** → 点 **Create repository**
3. 新页面中间有一行小字 **uploading an existing file**，点它
4. 解压 `观鸟手账_源码_网页上传版.zip`，**打开**里面的 `birdjournal` 文件夹
5. 把里面的**所有文件和文件夹**（`backend`、`renderer`、`assets`、`tests`、`docs`、`main.js`、`README.md` 等）一起选中，拖进网页的虚线框
   - 不要拖 `birdjournal` 这个外层文件夹本身，要拖它**里面的内容**
6. 页面下拉 → 点绿色 **Commit changes** → 等它传完（约 2MB，很快）

---

## 第 3 步：把安装包放上去（用 Releases，链接最稳）

127MB 的 AppImage 不适合直接塞进源码目录，用 **Releases**（发布页）放，下载链接最干净。

1. 打开你的仓库页 → 右侧栏 **Releases** → **Create a new release**
2. **Choose a tag**：下拉里如果已经有 `v0.4.0` 就选它；没有就手动输入 `v0.4.0`，再点 **Create new tag**
3. **Release title** 填 `观鸟手账 v0.4.0 交付版`
4. 描述框里贴几句：功能、如何安装、如何开启真实识别（照抄 README 即可）
5. 页面下方 **Attach binaries by dropping them here**：拖入 `观鸟手账_BirdJournal-0.4.0.AppImage`，等它传完（网速慢的话 5～10 分钟，别关页面）
6. 点 **Publish release** → 发布后这个页面的网址，就是说明文档要填的「安装包下载链接」

> GitHub 单个文件上限 2GB，127MB 没问题。

---

## 第 4 步：三个链接，发给老师前先填进文档

| 文档里的占位符 | 填什么 |
|---|---|
| 【待填：GitHub 仓库链接】 | `https://github.com/你的用户名/birdjournal` |
| 【待填：安装包下载链接】 | 第 3 步发布出来的 Releases 页面网址 |
| 【待填：演示视频链接】 | 视频上传后的地址（B 站 / 网盘分享链接都行） |

把这三个链接发我，我直接替你填进 `观鸟手账_作品说明文档.docx`。

---

## 常见问题

**Q：一定要用命令行吗？**
不用。全程只需要点鼠标，方案 A 连一条命令都不用敲。

**Q：提示邮箱没验证 / 一直转圈？**
去邮箱点验证邮件里的按钮；上传卡住就换个网络（手机热点也行），刷新页面重来。

**Q：能传 `.zip` 上去吗？**
能，但老师点开看不到源码内容，体验差。按上面步骤传**文件**，不要传压缩包。

**Q：仓库设成 Private 行不行？**
最好 Public。Private 的话老师点链接要先登录，等于打不开。

**Q：AppImage 是 Linux 的，老师用 Windows 怎么办？**
文档第四章已写明支持 Windows/macOS/Linux，并提供了源码运行方式；如果需要在 Windows 出 `.exe`，在一台 Windows 电脑上执行 `npm install && npm run dist` 即可，命令写在 README 里。
