# 流动性提示器

一眼看出现在市场的水深不深。最上面一盏灯是整体资本市场，下面 16 个市场各一盏，分好、中、差三档，每两周更新一次。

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

## 在自己电脑上跑

要有 Node 22.15 以上和 Python 3.12 以上，不用装别的：

```
python3 scripts/update.py --force     # 取数、写入、写简报，两三分钟
python3 scripts/build.py              # 重做 index.html
python3 scripts/check.py              # 用另一套写法核对页面的每个数字
```

不构成投资建议。两种字体的许可在 `src/OFL.txt`。
