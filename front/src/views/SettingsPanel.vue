<template>
  <div class="site-settings">
    <div class="panel-toolbar">
      <div class="toolbar-hint">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 21v-6.5" /><path d="M4 10.5V3" /><path d="M12 21v-9" /><path d="M12 8V3" /><path d="M20 21v-5" /><path d="M20 12V3" /><path d="M1.8 14.5h4.4" /><path d="M9.8 8h4.4" /><path d="M17.8 16h4.4" /></svg>
        <span>配置图床对外访问策略，保存后立即生效，无需重启服务</span>
      </div>
      <div class="toolbar-actions">
        <el-button size="small" :icon="Refresh" :loading="loading" @click="fetchSettings">刷新</el-button>
      </div>
    </div>

    <div v-if="loadError" class="ss-notice is-error">
      <el-icon><WarningFilled /></el-icon>
      <span>{{ loadError }}</span>
    </div>

    <div v-loading="loading" class="ss-body">
      <!-- 站点信息 -->
      <section class="ss-card">
        <div class="ss-card-title">
          <span class="ss-card-icon is-blue"><el-icon><Setting /></el-icon></span>
          <div>
            <h3>站点信息</h3>
            <p>自定义网站名称、副标题、系统 Logo 与页脚文案，保存后登录页与主界面立即生效</p>
          </div>
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>网站名称</span>
            <small>显示在侧边栏、登录页与浏览器标题；留空恢复默认 MiniPic</small>
          </div>
          <el-input v-model="form.site_name" maxlength="64" placeholder="MiniPic" class="ss-text-input" :disabled="!isAdmin" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>网站副标题</span>
            <small>显示在网站名称下方的小字标识，例如 MINIPIC</small>
          </div>
          <el-input v-model="form.site_subtitle" maxlength="64" placeholder="MINIPIC" class="ss-text-input" :disabled="!isAdmin" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>副标题对齐方式</span>
            <small>控制副标题在侧边栏品牌区、登录页与注册页的对齐方式；两端对齐会将单行副标题拉伸铺满可用宽度</small>
          </div>
          <el-radio-group v-model="form.site_subtitle_align" class="ss-align-group" :disabled="!isAdmin">
            <el-radio-button value="left">左对齐</el-radio-button>
            <el-radio-button value="center">居中</el-radio-button>
            <el-radio-button value="right">右对齐</el-radio-button>
            <el-radio-button value="justify">两端对齐</el-radio-button>
          </el-radio-group>
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>系统 Logo</span>
            <small>支持 PNG / JPG / WebP / GIF，建议 1:1 方形，大小不超过 512KB；未设置时使用默认图标</small>
          </div>
          <div class="ss-logo-row">
            <span class="ss-logo-preview" :class="{ 'has-logo': form.site_logo }">
              <img v-if="form.site_logo" :src="form.site_logo" alt="logo" />
              <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <rect x="3" y="5" width="18" height="14" rx="3" />
                <path d="M3 15.5l4.5-4 3.5 3 3-2.5 7 5" />
                <circle cx="8.6" cy="9.4" r="1.3" fill="currentColor" stroke="none" />
              </svg>
            </span>
            <input ref="logoInput" type="file" accept="image/png,image/jpeg,image/webp,image/gif" class="ss-logo-input" @change="onLogoChange" />
            <el-button :disabled="!isAdmin" @click="logoInput?.click()">{{ form.site_logo ? '更换 Logo' : '上传 Logo' }}</el-button>
            <el-button v-if="form.site_logo" :disabled="!isAdmin" @click="clearLogo">恢复默认</el-button>
          </div>
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>显示页脚</span>
            <small>控制主界面与登录页底部的版权 / 备案信息显示</small>
          </div>
          <el-switch v-model="form.site_footer_enabled" :disabled="!isAdmin" />
        </div>

        <div class="ss-row ss-row-col">
          <div class="ss-row-label">
            <span>页脚内容</span>
            <small>支持自定义 <b>HTML</b>（如 <code>&lt;a&gt;</code>、<code>&lt;span style="color:..."&gt;</code>、<code>&lt;br&gt;</code>）与 <code>{year}</code>、<code>{site_name}</code> 占位符，兼容 <code>[文字](https://...)</code> 纯文本链接；留空恢复默认模板，危险标签与脚本会在展示时自动过滤</small>
          </div>
          <div class="ss-footer-box">
            <div class="ss-footer-row">
              <el-input
                v-model="form.site_footer"
                type="textarea"
                :rows="4"
                maxlength="5000"
                show-word-limit
                spellcheck="false"
                :placeholder="DEFAULT_SITE_FOOTER"
                class="ss-footer-input"
                :disabled="!isAdmin || !form.site_footer_enabled"
              />
            </div>
            <div class="ss-footer-tools">
              <el-button size="small" text type="primary" :disabled="!isAdmin" @click="insertFooterLink">插入链接</el-button>
              <el-button size="small" text type="primary" :disabled="!isAdmin" @click="insertFooterColorText">彩色文字</el-button>
              <el-button size="small" text :disabled="!isAdmin" @click="fillFooterExample">填入 HTML 示例</el-button>
              <el-button size="small" text :disabled="!isAdmin" @click="resetFooter">恢复默认</el-button>
            </div>
            <div class="ss-footer-preview" :class="{ 'is-disabled': !form.site_footer_enabled }">
              <div class="ss-footer-preview-head">实时预览{{ form.site_footer_enabled ? '' : '（页脚已关闭显示）' }}</div>
              <div class="ss-footer-preview-body" v-html="footerPreviewHtml"></div>
            </div>
          </div>
        </div>

        <div class="ss-actions">
          <span class="ss-meta">Logo 与页脚修改需点击保存设置才会生效</span>
          <el-button type="primary" :loading="saving" :disabled="!isAdmin" @click="saveSettings">保存设置</el-button>
        </div>
      </section>

      <!-- 账号注册 -->
      <section class="ss-card">
        <div class="ss-card-title">
          <span class="ss-card-icon is-blue"><el-icon><Setting /></el-icon></span>
          <div>
            <h3>开放自助注册</h3>
            <p>关闭后登录页隐藏注册入口，注册接口直接拒绝新账号；已有账号不受影响</p>
          </div>
          <el-switch v-model="form.register_enabled" class="ss-switch" :disabled="!isAdmin" />
        </div>
      </section>

      <!-- 邮件服务 -->
      <section class="ss-card">
        <div class="ss-card-title">
          <span class="ss-card-icon is-green"><el-icon><Message /></el-icon></span>
          <div>
            <h3>邮件服务（SMTP）</h3>
            <p>用于邮箱注册验证码发送；开启并填写完整后，用户注册必须填写邮箱验证码</p>
          </div>
          <el-switch v-model="form.smtp_enabled" class="ss-switch" :disabled="!isAdmin" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>SMTP 主机</span>
            <small>例如 smtp.qq.com、smtp.163.com、smtp.gmail.com</small>
          </div>
          <el-input v-model="form.smtp_host" placeholder="smtp.qq.com" class="ss-text-input" :disabled="!form.smtp_enabled || !isAdmin" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>端口与加密方式</span>
            <small>SSL 常用 465，STARTTLS 常用 587；不加密仅建议内网 SMTP 使用</small>
          </div>
          <div class="ss-inline-inputs">
            <el-input-number v-model="form.smtp_port" :min="1" :max="65535" :disabled="!form.smtp_enabled || !isAdmin" class="ss-number" />
            <el-select v-model="form.smtp_encryption" :disabled="!form.smtp_enabled || !isAdmin" class="ss-select">
              <el-option label="SSL" value="ssl" />
              <el-option label="STARTTLS" value="starttls" />
              <el-option label="不加密" value="none" />
            </el-select>
          </div>
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>SMTP 用户名</span>
            <small>通常为完整邮箱地址；部分内网 SMTP 可留空</small>
          </div>
          <el-input v-model="form.smtp_username" placeholder="your@mail.com" class="ss-text-input" :disabled="!form.smtp_enabled || !isAdmin" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>SMTP 密码 / 授权码</span>
            <small>QQ / 163 等邮箱需填写 SMTP 授权码而非登录密码；留空表示不修改已保存密码</small>
          </div>
          <el-input
            v-model="form.smtp_password"
            type="password"
            show-password
            :placeholder="form.smtp_password_set ? '已保存，留空表示不修改' : '请输入 SMTP 密码或授权码'"
            class="ss-text-input"
            :disabled="!form.smtp_enabled || !isAdmin"
          />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>发件邮箱</span>
            <small>验证码邮件的 From 地址，通常与 SMTP 用户名一致</small>
          </div>
          <el-input v-model="form.smtp_from_email" placeholder="your@mail.com" class="ss-text-input" :disabled="!form.smtp_enabled || !isAdmin" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>发件人名称</span>
            <small>收件人看到的发件人名称，留空则使用网站名称</small>
          </div>
          <el-input v-model="form.smtp_from_name" maxlength="128" :placeholder="form.site_name || 'MiniPic'" class="ss-text-input" :disabled="!form.smtp_enabled || !isAdmin" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>发送测试邮件</span>
            <small>先保存配置，再输入收件邮箱发送测试邮件验证 SMTP 是否可用</small>
          </div>
          <div class="ss-inline-inputs">
            <el-input v-model="testEmail" placeholder="收件邮箱" />
            <el-button :loading="testingEmail" :disabled="!isAdmin || !form.smtp_enabled" @click="sendTestEmail">发送测试</el-button>
          </div>
        </div>

        <div class="ss-actions">
          <span class="ss-meta">{{ form.smtp_enabled ? '保存后注册页将显示邮箱与验证码输入框' : '未开启时用户仍可使用用户名密码注册' }}</span>
          <el-button type="primary" :loading="saving" :disabled="!isAdmin" @click="saveSettings">保存设置</el-button>
        </div>
      </section>

      <!-- 告警通知 -->
      <section class="ss-card">
        <div class="ss-card-title">
          <span class="ss-card-icon is-blue"><el-icon><WarningFilled /></el-icon></span>
          <div>
            <h3>告警通知</h3>
            <p>存储配额接近上限或调度同步失败时，通过 Webhook 或邮件发送告警；同一事件在冷却时间内只通知一次</p>
          </div>
          <el-switch v-model="form.alert_enabled" class="ss-switch" :disabled="!isAdmin" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>Webhook 地址</span>
            <small>接收 JSON POST 的 http(s) 地址，例如企业微信 / 钉钉机器人或自建通知服务；与告警邮箱至少填写一项</small>
          </div>
          <el-input v-model="form.alert_webhook_url" placeholder="https://example.com/webhook" class="ss-text-input" :disabled="!form.alert_enabled || !isAdmin" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>告警邮箱</span>
            <small>通过上方 SMTP 配置发送告警邮件；未开启 SMTP 时该通道不可用</small>
          </div>
          <el-input v-model="form.alert_email" placeholder="admin@example.com" class="ss-text-input" :disabled="!form.alert_enabled || !isAdmin" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>配额告警阈值（%）</span>
            <small>平台或个人存储用量达到配额该百分比时触发告警</small>
          </div>
          <el-input-number v-model="form.alert_quota_percent" :min="1" :max="100" :step="5" :disabled="!form.alert_enabled || !isAdmin" class="ss-number" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>同步失败告警</span>
            <small>定时同步任务执行失败时发送告警通知</small>
          </div>
          <el-switch v-model="form.alert_sync_fail_enabled" :disabled="!form.alert_enabled || !isAdmin" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>冷却时间（分钟）</span>
            <small>同一告警事件两次通知的最小间隔，0 表示不限制</small>
          </div>
          <el-input-number v-model="form.alert_min_interval_minutes" :min="0" :max="1440" :step="5" :disabled="!form.alert_enabled || !isAdmin" class="ss-number" />
        </div>

        <div class="ss-actions">
          <span class="ss-meta">告警配置随站点设置一起保存并及时生效</span>
          <el-button type="primary" :loading="saving" :disabled="!isAdmin" @click="saveSettings">保存设置</el-button>
        </div>
      </section>

      <!-- 防盗链 -->
      <section class="ss-card">
        <div class="ss-card-title">
          <span class="ss-card-icon"><el-icon><Lock /></el-icon></span>
          <div>
            <h3>图片防盗链</h3>
            <p>开启后，只有白名单来源（或同源请求）才能通过本站外链与直链加载图片，防止图片被其他站点盗用流量</p>
          </div>
          <el-switch v-model="form.hotlink_enabled" class="ss-switch" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>允许空 Referer</span>
            <small>浏览器直接打开图片、部分客户端（如 Markdown 渲染器）不携带 Referer；关闭后这些请求也会被拦截</small>
          </div>
          <el-switch v-model="form.hotlink_allow_empty" :disabled="!form.hotlink_enabled" />
        </div>

        <div class="ss-row ss-row-col">
          <div class="ss-row-label">
            <span>Referer 白名单</span>
            <small>每行一个域名，支持 <code>example.com</code>（含子域名）与 <code>*.example.com</code>；粘贴完整 URL 会自动提取域名；本站同源请求始终放行</small>
          </div>
          <el-input
            v-model="form.whitelistText"
            type="textarea"
            :rows="7"
            resize="vertical"
            :disabled="!form.hotlink_enabled"
            placeholder="example.com&#10;*.blog.example.com&#10;docs.myproject.dev"
          />
        </div>

        <div class="ss-actions">
          <span class="ss-meta" v-if="meta.updated_by">
            上次保存：{{ meta.updated_by }} · {{ formatDate(meta.updated_at) }}
          </span>
          <span v-else class="ss-meta">尚未保存过配置</span>
          <el-button type="primary" :loading="saving" :disabled="!isAdmin" @click="saveSettings">保存设置</el-button>
        </div>
      </section>

      <!-- 图片处理 -->
      <section class="ss-card">
        <div class="ss-card-title">
          <span class="ss-card-icon is-green"><el-icon><Picture /></el-icon></span>
          <div>
            <h3>图片处理</h3>
            <p>上传后后台自动生成缩略图、中等尺寸与压缩版（WebP），图库、相册与收藏夹优先加载缩略图，减少流量并提升加载速度<span v-if="imageEngine" class="ss-engine">当前引擎：{{ imageEngine }}</span></p>
          </div>
          <el-switch v-model="form.image_process_enabled" class="ss-switch" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>缩略图最大宽度</span>
            <small>列表卡片使用（thumb），高度按比例缩放；建议 320–640</small>
          </div>
          <el-input-number v-model="form.thumb_max_width" :min="64" :max="2048" :step="40" :disabled="!form.image_process_enabled" class="ss-number" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>中等尺寸最大宽度</span>
            <small>详情预览与文章正文使用（medium），高度按比例缩放；建议 960–1600</small>
          </div>
          <el-input-number v-model="form.medium_max_width" :min="64" :max="4096" :step="80" :disabled="!form.image_process_enabled" class="ss-number" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>生成压缩版（WebP）</span>
            <small>额外生成一份全尺寸压缩 WebP（compressed），压缩后体积无收益时自动跳过；原图始终保留</small>
          </div>
          <el-switch v-model="form.compress_enabled" :disabled="!form.image_process_enabled" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>压缩版最大宽度</span>
            <small>压缩版输出尺寸上限，超过则等比缩小；建议 1600–2560</small>
          </div>
          <el-input-number v-model="form.compress_max_width" :min="64" :max="8192" :step="80" :disabled="!form.image_process_enabled || !form.compress_enabled" class="ss-number" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>压缩质量</span>
            <small>WebP 编码质量（1–100）：数值越大越清晰、体积越大；建议 75–85</small>
          </div>
          <el-input-number v-model="form.compress_quality" :min="1" :max="100" :step="1" :disabled="!form.image_process_enabled || !form.compress_enabled" class="ss-number" />
        </div>

        <div class="ss-actions">
          <span class="ss-meta">修改策略对之后上传的图片生效；旧图片可点击右侧按钮补生成</span>
          <div class="ss-actions-right">
            <el-button :loading="backfilling" :disabled="!isAdmin || !form.image_process_enabled" @click="backfillVariants">为历史图片补生成</el-button>
            <el-button type="primary" :loading="saving" :disabled="!isAdmin" @click="saveSettings">保存设置</el-button>
          </div>
        </div>
      </section>

      <!-- 图片代理 -->
      <section class="ss-card">
        <div class="ss-card-title">
          <span class="ss-card-icon is-purple"><el-icon><MagicStick /></el-icon></span>
          <div>
            <h3>图片代理</h3>
            <p>通过 <code>/proxy/plain/...</code> 地址访问图片时，按所选压缩策略实时处理后返回（imgproxy 风格 URL），适合作为外链前缀或 CDN 回源</p>
          </div>
          <el-switch v-model="form.proxy_enabled" class="ss-switch" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>压缩策略</span>
            <small>选择预设会自动填充下方格式、质量与最大宽度；手动调整任一参数会切换为「自定义」</small>
          </div>
          <el-select v-model="form.proxy_preset" :disabled="!form.proxy_enabled" class="ss-select" @change="onProxyPresetChange">
            <el-option v-for="p in PROXY_PRESET_OPTIONS" :key="p.value" :label="p.label" :value="p.value" />
          </el-select>
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>压缩后端</span>
            <small>内置处理器：由本站 pyvips（libvips）实时压缩并做内存缓存，libvips 不可用时自动回退 Pillow；外部 imgproxy：转发到自建 imgproxy 服务（需能访问本站 /proxy/src 回源地址）</small>
          </div>
          <el-select v-model="form.proxy_engine" :disabled="!form.proxy_enabled" class="ss-select">
            <el-option label="内置处理器（pyvips / libvips）" value="builtin" />
            <el-option label="外部 imgproxy 服务" value="imgproxy" />
          </el-select>
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>输出格式</span>
            <small>自动：浏览器支持 WebP 时输出 WebP，否则保持源格式；保持原格式：只缩放不转格式（适合 PNG 透明图）</small>
          </div>
          <el-select v-model="form.proxy_format" :disabled="!form.proxy_enabled" class="ss-select" @change="onProxyDetailChange">
            <el-option label="自动（WebP 优先）" value="auto" />
            <el-option label="WebP" value="webp" />
            <el-option label="JPEG" value="jpeg" />
            <el-option label="PNG" value="png" />
            <el-option label="保持原格式（original）" value="original" />
          </el-select>
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>压缩质量</span>
            <small>编码质量（1–100）：数值越大越清晰、体积越大；建议 75–85</small>
          </div>
          <el-input-number v-model="form.proxy_quality" :min="1" :max="100" :step="1" :disabled="!form.proxy_enabled" class="ss-number" @change="onProxyDetailChange" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>默认最大宽度</span>
            <small>超过该宽度则等比缩小，0 表示不限制；URL 中可用 <code>w:</code> / <code>h:</code> 指令覆盖</small>
          </div>
          <el-input-number v-model="form.proxy_max_width" :min="0" :max="8192" :step="80" :disabled="!form.proxy_enabled" class="ss-number" @change="onProxyDetailChange" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>允许放大</span>
            <small>默认只缩小不放大；开启后小图会被放大到目标尺寸（也可在 URL 中用 <code>rs:fit:w:h:1</code> 单独指定）</small>
          </div>
          <el-switch v-model="form.proxy_upscale" :disabled="!form.proxy_enabled" @change="onProxyDetailChange" />
        </div>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>浏览器缓存时间（秒）</span>
            <small>返回响应的 Cache-Control 缓存时长，0 表示不缓存；建议 86400（一天）</small>
          </div>
          <el-input-number v-model="form.proxy_cache_max_age" :min="0" :max="31536000" :step="3600" :disabled="!form.proxy_enabled" class="ss-number" />
        </div>

        <template v-if="form.proxy_engine === 'imgproxy'">
          <div class="ss-row">
            <div class="ss-row-label">
              <span>imgproxy 服务地址</span>
              <small>例如 <code>http://imgproxy:8080</code>（不带路径前缀）；请求会转换为 imgproxy 的签名/明文 URL 转发</small>
            </div>
            <el-input v-model="form.proxy_imgproxy_url" :disabled="!form.proxy_enabled" placeholder="http://imgproxy:8080" class="ss-text-input" />
          </div>
          <div class="ss-row">
            <div class="ss-row-label">
              <span>imgproxy Key / Salt（hex，可选）</span>
              <small>与 imgproxy 的 <code>IMGPROXY_KEY</code> / <code>IMGPROXY_SALT</code> 保持一致；留空则以明文 URL（insecure）转发</small>
            </div>
            <div class="ss-inline-inputs">
              <el-input v-model="form.proxy_imgproxy_key" :disabled="!form.proxy_enabled" placeholder="IMGPROXY_KEY（hex）" />
              <el-input v-model="form.proxy_imgproxy_salt" :disabled="!form.proxy_enabled" placeholder="IMGPROXY_SALT（hex）" />
            </div>
          </div>
          <div class="ss-row">
            <div class="ss-row-label">
              <span>对外访问地址（imgproxy 回源用）</span>
              <small>imgproxy 所在网络访问本站的地址，原图通过带签名的 <code>/proxy/src/...</code> 提供；留空则使用当前浏览器访问地址，Docker 内网部署请填写宿主机或容器可达地址</small>
            </div>
            <el-input v-model="form.proxy_public_base_url" :disabled="!form.proxy_enabled" placeholder="https://oss.example.com" class="ss-text-input" />
          </div>
        </template>

        <div class="ss-row">
          <div class="ss-row-label">
            <span>本地签名密钥（可选）</span>
            <small>配置后可使用 <code>/proxy/sig/&lt;signature&gt;/...</code> 签名地址，并作为回源端点 /proxy/src 的 HMAC 密钥；留空则自动使用 JWT_SECRET</small>
          </div>
          <div class="ss-inline-inputs">
            <el-input v-model="form.proxy_sign_key" :disabled="!form.proxy_enabled" placeholder="签名 Key（可选）" />
            <el-input v-model="form.proxy_sign_salt" :disabled="!form.proxy_enabled" placeholder="签名 Salt（可选）" />
          </div>
        </div>

        <div class="ss-tip">
          <el-icon><InfoFilled /></el-icon>
          <span>
            默认地址：<code>{{ origin }}/proxy/plain/&lt;bucket&gt;/&lt;object_key&gt;</code>；带指令：<code>{{ origin }}/proxy/plain/w:800/q:75/f:webp/&lt;bucket&gt;/&lt;object_key&gt;</code>。
            支持指令：<code>w</code>、<code>h</code>、<code>q</code>、<code>f</code>、<code>rs:fit|fill|force:宽:高</code>、<code>g</code>；GIF / SVG 等非静态图片与「原图直出」策略直接透传原图。
          </span>
        </div>

        <div class="ss-actions">
          <span class="ss-meta">修改策略后对新请求立即生效；已缓存的处理结果随浏览器/CDN 缓存时间过期</span>
          <el-button type="primary" :loading="saving" :disabled="!isAdmin" @click="saveSettings">保存设置</el-button>
        </div>
      </section>

      <!-- 访问入口说明 -->
      <section class="ss-card ss-info-card">
        <div class="ss-card-title">
          <span class="ss-card-icon is-blue"><el-icon><Link /></el-icon></span>
          <div>
            <h3>公开访问入口与防盗链生效范围</h3>
            <p>以下入口由本服务直接回源存储并校验防盗链，同时计入访问统计</p>
          </div>
        </div>
        <div class="ss-endpoints">
          <div class="ss-endpoint">
            <code>{{ origin }}/f/&lt;file_id&gt;</code>
            <span>文件直链：按文件 ID 访问原图，适合站内引用或固定链接</span>
          </div>
          <div class="ss-endpoint">
            <code>{{ origin }}/proxy/plain/&lt;bucket&gt;/&lt;key&gt;</code>
            <span>图片代理：按「图片代理」压缩策略实时压缩后返回，支持 imgproxy 风格处理指令</span>
          </div>
        </div>
        <div class="ss-tip">
          <el-icon><InfoFilled /></el-icon>
          <span>通过 CDN 或对象存储自定义域名直连的地址不经过本服务，防盗链需在 CDN / 存储端另行配置 Referer 白名单。</span>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { message } from '../utils/message'
import { apiFetch } from '../utils/api'
import { getUser } from '../utils/auth'
import { getServerOrigin } from '../utils/desktop'
import { formatDate } from '../utils/file'
import { applySiteInfo, renderFooterHtml, DEFAULT_SITE_FOOTER } from '../utils/site'
import { Refresh, Lock, Link, Picture, MagicStick, WarningFilled, InfoFilled, Setting, Message } from '@element-plus/icons-vue'

const loading = ref(false)
const saving = ref(false)
const loadError = ref('')
const meta = reactive({ updated_by: null, updated_at: null })
const logoInput = ref(null)
const testEmail = ref('')
const testingEmail = ref(false)

const form = reactive({
  register_enabled: true,
  site_name: 'MiniPic',
  site_subtitle: 'MINIPIC',
  site_subtitle_align: 'left',
  site_logo: '',
  site_footer_enabled: true,
  site_footer: '',
  smtp_enabled: false,
  smtp_host: '',
  smtp_port: 465,
  smtp_username: '',
  smtp_password: '',
  smtp_password_set: false,
  smtp_encryption: 'ssl',
  smtp_from_email: '',
  smtp_from_name: '',
  hotlink_enabled: false,
  hotlink_allow_empty: true,
  whitelistText: '',
  image_process_enabled: true,
  thumb_max_width: 480,
  medium_max_width: 1280,
  compress_enabled: true,
  compress_max_width: 1920,
  compress_quality: 82,
  proxy_enabled: true,
  proxy_engine: 'builtin',
  proxy_preset: 'balanced',
  proxy_format: 'auto',
  proxy_quality: 82,
  proxy_max_width: 1920,
  proxy_upscale: false,
  proxy_cache_max_age: 86400,
  proxy_public_base_url: '',
  proxy_sign_key: '',
  proxy_sign_salt: '',
  proxy_imgproxy_url: '',
  proxy_imgproxy_key: '',
  proxy_imgproxy_salt: '',
  alert_enabled: false,
  alert_webhook_url: '',
  alert_email: '',
  alert_quota_percent: 90,
  alert_sync_fail_enabled: true,
  alert_min_interval_minutes: 30,
})

const PROXY_PRESET_OPTIONS = [
  { value: 'balanced', label: '均衡（推荐）' },
  { value: 'quality', label: '高画质' },
  { value: 'traffic', label: '省流量' },
  { value: 'original', label: '原图直出' },
  { value: 'custom', label: '自定义' },
]
const PROXY_PRESETS = {
  balanced: { format: 'auto', quality: 82, max_width: 1920, upscale: false },
  quality: { format: 'webp', quality: 92, max_width: 2560, upscale: false },
  traffic: { format: 'webp', quality: 72, max_width: 1280, upscale: false },
  original: { format: 'original', quality: 95, max_width: 0, upscale: false },
}

function onProxyPresetChange(val) {
  const preset = PROXY_PRESETS[val]
  if (!preset) return
  form.proxy_format = preset.format
  form.proxy_quality = preset.quality
  form.proxy_max_width = preset.max_width
  form.proxy_upscale = preset.upscale
}

function onProxyDetailChange() {
  if (form.proxy_preset !== 'custom') form.proxy_preset = 'custom'
}
const backfilling = ref(false)
const imageEngine = ref('')

const isAdmin = computed(() => (getUser()?.role || '') === 'admin')
const origin = computed(() => getServerOrigin())

async function fetchSettings() {
  loading.value = true
  loadError.value = ''
  try {
    const data = await apiFetch('/api/settings/site')
    imageEngine.value = data.image_engine || ''
    form.register_enabled = data.register_enabled !== false
    form.site_name = data.site_name || 'MiniPic'
    form.site_subtitle = data.site_subtitle || 'MINIPIC'
    form.site_subtitle_align = data.site_subtitle_align || 'left'
    form.site_logo = data.site_logo || ''
    form.site_footer_enabled = data.site_footer_enabled !== false
    form.site_footer = data.site_footer || ''
    form.smtp_enabled = !!data.smtp_enabled
    form.smtp_host = data.smtp_host || ''
    form.smtp_port = data.smtp_port || 465
    form.smtp_username = data.smtp_username || ''
    form.smtp_password = ''
    form.smtp_password_set = !!data.smtp_password_set
    form.smtp_encryption = data.smtp_encryption || 'ssl'
    form.smtp_from_email = data.smtp_from_email || ''
    form.smtp_from_name = data.smtp_from_name || ''
    form.hotlink_enabled = !!data.hotlink_enabled
    form.hotlink_allow_empty = !!data.hotlink_allow_empty
    form.whitelistText = (data.hotlink_whitelist || []).join('\n')
    form.image_process_enabled = data.image_process_enabled !== false
    form.thumb_max_width = data.thumb_max_width || 480
    form.medium_max_width = data.medium_max_width || 1280
    form.compress_enabled = data.compress_enabled !== false
    form.compress_max_width = data.compress_max_width || 1920
    form.compress_quality = data.compress_quality || 82
    form.proxy_enabled = data.proxy_enabled !== false
    form.proxy_engine = data.proxy_engine || 'builtin'
    form.proxy_preset = data.proxy_preset || 'balanced'
    form.proxy_format = data.proxy_format || 'auto'
    form.proxy_quality = data.proxy_quality ?? 82
    form.proxy_max_width = data.proxy_max_width ?? 1920
    form.proxy_upscale = !!data.proxy_upscale
    form.proxy_cache_max_age = data.proxy_cache_max_age ?? 86400
    form.proxy_public_base_url = data.proxy_public_base_url || ''
    form.proxy_sign_key = data.proxy_sign_key || ''
    form.proxy_sign_salt = data.proxy_sign_salt || ''
    form.proxy_imgproxy_url = data.proxy_imgproxy_url || ''
    form.proxy_imgproxy_key = data.proxy_imgproxy_key || ''
    form.proxy_imgproxy_salt = data.proxy_imgproxy_salt || ''
    form.alert_enabled = !!data.alert_enabled
    form.alert_webhook_url = data.alert_webhook_url || ''
    form.alert_email = data.alert_email || ''
    form.alert_quota_percent = data.alert_quota_percent ?? 90
    form.alert_sync_fail_enabled = data.alert_sync_fail_enabled !== false
    form.alert_min_interval_minutes = data.alert_min_interval_minutes ?? 30
    meta.updated_by = data.updated_by || null
    meta.updated_at = data.updated_at || null
  } catch (e) {
    loadError.value = '加载站点设置失败：' + (e.message || e)
  } finally {
    loading.value = false
  }
}

async function saveSettings() {
  saving.value = true
  try {
    const whitelist = form.whitelistText
      .split(/[\n,]/)
      .map((s) => s.trim())
      .filter(Boolean)
    const data = await apiFetch('/api/settings/site', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        register_enabled: form.register_enabled,
        site_name: form.site_name,
        site_subtitle: form.site_subtitle,
        site_subtitle_align: form.site_subtitle_align,
        site_logo: form.site_logo,
        site_footer_enabled: form.site_footer_enabled,
        site_footer: form.site_footer,
        smtp_enabled: form.smtp_enabled,
        smtp_host: form.smtp_host,
        smtp_port: form.smtp_port,
        smtp_username: form.smtp_username,
        smtp_password: form.smtp_password || null,
        smtp_encryption: form.smtp_encryption,
        smtp_from_email: form.smtp_from_email,
        smtp_from_name: form.smtp_from_name,
        hotlink_enabled: form.hotlink_enabled,
        hotlink_allow_empty: form.hotlink_allow_empty,
        hotlink_whitelist: whitelist,
        image_process_enabled: form.image_process_enabled,
        thumb_max_width: form.thumb_max_width,
        medium_max_width: form.medium_max_width,
        compress_enabled: form.compress_enabled,
        compress_max_width: form.compress_max_width,
        compress_quality: form.compress_quality,
        proxy_enabled: form.proxy_enabled,
        proxy_engine: form.proxy_engine,
        proxy_preset: form.proxy_preset,
        proxy_format: form.proxy_format,
        proxy_quality: form.proxy_quality,
        proxy_max_width: form.proxy_max_width,
        proxy_upscale: form.proxy_upscale,
        proxy_cache_max_age: form.proxy_cache_max_age,
        proxy_public_base_url: form.proxy_public_base_url,
        proxy_sign_key: form.proxy_sign_key,
        proxy_sign_salt: form.proxy_sign_salt,
        proxy_imgproxy_url: form.proxy_imgproxy_url,
        proxy_imgproxy_key: form.proxy_imgproxy_key,
        proxy_imgproxy_salt: form.proxy_imgproxy_salt,
        alert_enabled: form.alert_enabled,
        alert_webhook_url: form.alert_webhook_url,
        alert_email: form.alert_email,
        alert_quota_percent: form.alert_quota_percent,
        alert_sync_fail_enabled: form.alert_sync_fail_enabled,
        alert_min_interval_minutes: form.alert_min_interval_minutes,
      }),
    })
    form.whitelistText = (data.hotlink_whitelist || []).join('\n')
    form.register_enabled = data.register_enabled !== false
    form.site_name = data.site_name || 'MiniPic'
    form.site_subtitle = data.site_subtitle || 'MINIPIC'
    form.site_subtitle_align = data.site_subtitle_align || 'left'
    form.site_logo = data.site_logo || ''
    form.site_footer_enabled = data.site_footer_enabled !== false
    form.site_footer = data.site_footer || ''
    form.smtp_password = ''
    form.smtp_password_set = !!data.smtp_password_set
    applySiteInfo({
      site_name: data.site_name,
      site_subtitle: data.site_subtitle,
      site_subtitle_align: data.site_subtitle_align,
      site_logo: data.site_logo,
      site_footer_enabled: data.site_footer_enabled,
      site_footer: data.site_footer,
      email_verify_enabled: data.email_verify_enabled,
      register_enabled: data.register_enabled !== false,
    })
    meta.updated_by = data.updated_by || null
    meta.updated_at = data.updated_at || null
    message.success('站点设置已保存并生效')
  } catch (e) {
    message.error('保存失败：' + (e.message || e))
  } finally {
    saving.value = false
  }
}

function onLogoChange(event) {
  const file = event.target.files && event.target.files[0]
  event.target.value = ''
  if (!file) return
  const allowed = ['image/png', 'image/jpeg', 'image/webp', 'image/gif']
  if (!allowed.includes(file.type)) {
    message.error('仅支持 PNG / JPG / WebP / GIF 图片')
    return
  }
  if (file.size > 512 * 1024) {
    message.error('Logo 图片不能超过 512KB')
    return
  }
  const reader = new FileReader()
  reader.onload = () => {
    form.site_logo = String(reader.result || '')
    message.success('Logo 已选择，点击保存设置后生效')
  }
  reader.onerror = () => message.error('读取 Logo 图片失败')
  reader.readAsDataURL(file)
}

function clearLogo() {
  form.site_logo = ''
  message.info('已恢复默认 Logo，点击保存设置后生效')
}

const footerPreviewHtml = computed(() => renderFooterHtml(form.site_footer, form.site_name))

function appendFooterSnippet(snippet) {
  form.site_footer = `${(form.site_footer || '').trim()} ${snippet}`.trim()
}

function insertFooterLink() {
  appendFooterSnippet('<a href="https://" target="_blank">链接文字</a>')
}

function insertFooterColorText() {
  appendFooterSnippet('<span style="color: #6366f1;">自定义文字</span>')
}

function fillFooterExample() {
  form.site_footer =
    '© {year} <span style="font-weight:600;color:#6366f1;">{site_name}</span> · ' +
    '<a href="https://beian.miit.gov.cn" target="_blank">豫ICP备2025146702号</a>'
  message.info('已填入 HTML 示例，可直接修改标签和样式，保存后生效')
}

function resetFooter() {
  form.site_footer = DEFAULT_SITE_FOOTER
  form.site_footer_enabled = true
  message.info('已填入默认页脚模板，点击保存设置后生效')
}

async function sendTestEmail() {
  const to = (testEmail.value || '').trim()
  if (!to || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(to)) {
    message.error('请输入正确的收件邮箱')
    return
  }
  testingEmail.value = true
  try {
    await apiFetch('/api/settings/email/test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ to_email: to }),
    })
    message.success('测试邮件已发送，请查收收件箱')
  } catch (e) {
    message.error('测试邮件发送失败：' + (e.message || e))
  } finally {
    testingEmail.value = false
  }
}

async function backfillVariants() {
  backfilling.value = true
  try {
    const res = await apiFetch('/api/files/process-variants?limit=20', { method: 'POST' })
    message.success(`已处理 ${res.count || 0} 张历史图片${res.count >= 20 ? '，可再次点击继续补生成' : ''}`)
  } catch (e) {
    message.error('补生成失败：' + (e.message || e))
  } finally {
    backfilling.value = false
  }
}

onMounted(fetchSettings)
</script>

<style scoped>
.site-settings {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.ss-notice {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  font-size: 13px;
  color: var(--warning);
  background: var(--warning-bg);
  border: 1px solid rgba(245, 158, 11, 0.25);
}
.ss-notice.is-error {
  color: var(--error);
  background: var(--error-bg);
  border-color: rgba(239, 68, 68, 0.25);
}
.ss-body {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.ss-card {
  position: relative;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  padding: 20px 22px;
  box-shadow: var(--shadow-sm);
}
.ss-card::before {
  content: "";
  position: absolute;
  inset: 0 0 auto 0;
  height: 1px;
  border-radius: inherit;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.12), transparent);
  pointer-events: none;
}
.ss-card-title {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--border-subtle);
  margin-bottom: 16px;
}
.ss-card-icon {
  width: 40px;
  height: 40px;
  border-radius: 12px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  color: var(--accent-light);
  background: var(--accent-bg);
  border: 1px solid var(--border-subtle);
  font-size: 18px;
}
.ss-card-icon.is-blue {
  color: #60a5fa;
  background: rgba(59, 130, 246, 0.12);
  border-color: rgba(59, 130, 246, 0.2);
}
.ss-card-icon.is-green {
  color: #34d399;
  background: rgba(16, 185, 129, 0.12);
  border-color: rgba(16, 185, 129, 0.2);
}
.ss-card-icon.is-purple {
  color: #7dd3fc;
  background: rgba(14, 165, 233, 0.13);
  border-color: rgba(14, 165, 233, 0.22);
}
.ss-engine {
  display: inline-block;
  margin-left: 10px;
  padding: 1px 8px;
  border-radius: 999px;
  font-size: 12px;
  color: var(--success);
  background: var(--success-bg);
  border: 1px solid rgba(52, 211, 153, 0.22);
  vertical-align: 1px;
}
.ss-select { width: 220px; flex-shrink: 0; }
.ss-text-input { width: 340px; flex-shrink: 0; }
.ss-footer-box {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 100%;
  max-width: 680px;
}
.ss-footer-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  width: 100%;
}
.ss-footer-input { flex: 1; min-width: 0; }
.ss-footer-input :deep(textarea) { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12.5px; }
.ss-footer-tools {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
}
.ss-footer-preview {
  border: 1px dashed var(--border-color, rgba(148, 163, 184, 0.4));
  border-radius: 8px;
  background: var(--bg-secondary, rgba(148, 163, 184, 0.06));
  overflow: hidden;
}
.ss-footer-preview.is-disabled { opacity: 0.55; }
.ss-footer-preview-head {
  padding: 5px 12px;
  font-size: 11.5px;
  color: var(--text-tertiary);
  border-bottom: 1px dashed var(--border-color, rgba(148, 163, 184, 0.25));
}
.ss-footer-preview-body {
  padding: 14px 12px;
  text-align: center;
  font-size: 12px;
  color: var(--text-secondary);
  word-break: break-word;
}
.ss-footer-preview-body :deep(p) { margin: 0; }
.ss-footer-preview-body :deep(a) { color: var(--el-color-primary); text-decoration: none; }
.ss-footer-preview-body :deep(a:hover) { text-decoration: underline; }
.ss-footer-preview-body :deep(img) { max-height: 20px; vertical-align: middle; }
.ss-align-group { flex-shrink: 0; }
.ss-align-group :deep(.el-radio-button__inner) { padding: 8px 14px; }
.ss-inline-inputs {
  display: flex;
  gap: 10px;
  width: 430px;
  flex-shrink: 0;
}
.ss-number { width: 150px; }
.ss-logo-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.ss-logo-preview {
  width: 44px;
  height: 44px;
  border-radius: 13px;
  overflow: hidden;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  background: var(--grad-brand);
  color: #fff;
  box-shadow: var(--shadow-glow), inset 0 1px 0 rgba(255, 255, 255, 0.3);
}
.ss-logo-preview.has-logo {
  background: transparent;
  box-shadow: none;
}
.ss-logo-preview.has-logo img { object-fit: contain; }
.ss-logo-preview img { width: 100%; height: 100%; object-fit: cover; display: block; }
.ss-logo-preview svg { width: 22px; height: 22px; }
.ss-logo-input { display: none; }
.ss-actions-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.ss-card-title > div {
  flex: 1;
  min-width: 0;
}
.ss-card-title h3 {
  font-size: 15px;
  font-weight: 600;
  color: var(--text-primary);
}
.ss-card-title p {
  font-size: 12.5px;
  color: var(--text-tertiary);
  line-height: 1.6;
  margin-top: 3px;
}
.ss-switch {
  flex-shrink: 0;
  margin-top: 4px;
}
.ss-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 14px 0;
  border-bottom: 1px dashed var(--border-subtle);
}
.ss-row:last-of-type { border-bottom: none; }
.ss-row-col {
  flex-direction: column;
  align-items: stretch;
  gap: 10px;
}
.ss-row-label {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.ss-row-label span {
  font-size: 14px;
  font-weight: 500;
  color: var(--text-primary);
}
.ss-row-label small {
  font-size: 12px;
  color: var(--text-tertiary);
  line-height: 1.6;
}
.ss-row-label code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 11.5px;
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--bg-hover);
  color: var(--accent-light);
}
.ss-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-top: 16px;
  border-top: 1px solid var(--border-subtle);
  margin-top: 8px;
}
.ss-meta {
  font-size: 12px;
  color: var(--text-tertiary);
}
.ss-endpoints {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.ss-endpoint {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 12px 14px;
  border-radius: var(--radius-md);
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
}
.ss-endpoint code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12.5px;
  color: var(--accent-light);
  word-break: break-all;
}
.ss-endpoint span {
  font-size: 12px;
  color: var(--text-tertiary);
  line-height: 1.6;
}
.ss-tip {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: 14px;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  background: var(--bg-elevated);
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.6;
}
.ss-tip .el-icon {
  color: var(--accent-light);
  margin-top: 2px;
  flex-shrink: 0;
}
@media (max-width: 760px) {
  .ss-endpoints { grid-template-columns: 1fr; }
  .ss-row { flex-wrap: wrap; }
  .ss-select, .ss-text-input, .ss-inline-inputs { width: 100%; flex-direction: column; }
  .ss-footer-box { max-width: none; }
}
</style>
