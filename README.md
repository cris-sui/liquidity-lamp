# 流动性提示器

一眼看出现在各个市场的流动性好不好、活跃度高不高。最上面是整体资本市场，中间一张四象限，下面 16 个市场各一盏灯，每两周更新一次。

它不占用任何 AI 的额度：GitHub 自己取数、核对、更新网页、发简报。

## 现在就能看

电脑上双击 `index.html` 就能看，数据都在里面，断网也行。手机上用下面开通的网址看。

## 第一次上传

已经在 GitHub 上看到这一页，就跳过这一段。

1. 打开 https://github.com/new ，名字填 `liquidity-lamp`，选 **Public**，点 **Create repository**。选 Private 也能自动更新、发简报，只是没有网址。
2. 在电脑上把压缩包解开。新仓库的页面上点 **uploading an existing file**，把解开的文件和文件夹全部拖进去，`.github` 也要，再点 **Commit changes**。Mac 默认不显示名字以点开头的文件夹，按 Command + Shift + 句号就能看到。

## 开通（只做一次）

1. **网址**：Settings → Pages，Branch 选 `main`，点 Save。过一两分钟，网址是 `https://你的用户名.github.io/liquidity-lamp/`。
2. **自动更新**：Actions → 左边「两周更新」→ 右边 **Run workflow** → 绿色按钮。这是试跑：每个网站取一遍，再看能不能存、能不能发消息，数据不动。几分钟后出现绿勾，Issues 里多一条「试跑通过」，就是全通了。

以后每周二早上 8:49（新加坡时间）它自己启动，满两周才更新。

> 左边没有「两周更新」，就是 `.github` 这个文件夹没传上来。补法：仓库首页点 **Add file** → **Create new file**，名字填 `.github/workflows/update.yml`，把压缩包里同名文件的内容贴进去，点 **Commit changes**。手机上也能做。

## 收简报

每次更新，它会在仓库的 **Issues** 里发一条，并指派给你。GitHub 会发邮件；手机装了 GitHub App、开了通知，也会推到手机上。没跑通也会在这里说一声。

## 换别的 AI 接手

把仓库地址，或者整个压缩包，发给它，说一句：「先读 AGENTS.md，再接着做。」规则、数据来源、踩过的坑、你定过的事，都写在里面。

## 放到自己的服务器上（亚马逊 VPS 之类，可选）

跟 GitHub 各跑各的，开一个就够。服务器要是 Linux，带 Python 3.9 以上，不用装别的：亚马逊的 Ubuntu 和 Amazon Linux 2023 直接能用。跑一次两三分钟，占内存 110 MB 左右，最小的机型也够。

登录服务器，贴一行。仓库已经传到 GitHub、设成公开的，用这行：

```
curl -L https://github.com/你的用户名/liquidity-lamp/archive/refs/heads/main.tar.gz | tar xz && bash liquidity-lamp-main/vps/install.sh
```

没传 GitHub 的，先把压缩包传到服务器，再用这行：

```
python3 -m zipfile -e liquidity-lamp.zip . && bash liquidity-lamp/vps/install.sh
```

它先把每个网站试取一遍，再设好每周二早上的定时、一个网页、一个推送频道，最后打印网址和频道名。

- **网页打不开**：去亚马逊后台给这台机器放行 TCP 8787。Lightsail 在实例的 Networking → IPv4 Firewall → Add rule，EC2 在安全组的入站规则。
- **浏览器写着「不安全」**：地址是 http 开头，没有域名证书，所以会这样标。页面里没有要填的东西，不碍事。
- **推送**：手机装 ntfy，不用注册，订阅它打印的频道名。想推到 Telegram，就在 `vps/settings` 里填机器人的 token 和你的 chat id，再跑 `python3 vps/lamp.py push` 试推一条。
- **换了 IP**：再跑一次 `bash vps/install.sh`。不要了：`bash vps/install.sh remove`。
- 服务器坏了、退租了，上面的东西就没了，GitHub 那份备份要留着。

## 在自己电脑上跑

Linux 带 Python 3.9 以上就行。Mac 和 Windows 要 Python 3.14，或者另装 Node 22.15 以上。最后那步核对要有 Node。

```
python3 scripts/update.py --force     # 取数、写入、写简报，两三分钟
python3 scripts/build.py              # 重做 index.html
python3 scripts/check.py              # 用另一套写法核对页面的每个数字
```

不构成投资建议。两种字体的许可在 `src/OFL.txt`。
