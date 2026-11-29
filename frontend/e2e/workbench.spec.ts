import {test,expect} from '@playwright/test';
test('persistent evidence, literal HTML, approval and rejection, submit and cancel',async({page})=>{
 const seeded=await (await page.request.post('/__fixture/reset')).json();
 await page.goto('/');
 await page.locator('aside button').filter({hasText:seeded.ready.slice(0,8)}).click();
 await expect(page.locator('article h2')).toHaveText('awaiting_approval');
 await expect(page.locator('pre').last()).toContainText('<script>window.pwned=1</script>');
 await expect(page.locator('pre').last()).toContainText('[显示已截断]');
 expect(await page.evaluate(()=>('pwned' in window))).toBe(false);
 await page.getByRole('button',{name:'批准当前摘要'}).click();
 await expect(page.locator('article')).toContainText('已批准，当前材料已绑定');
 await page.reload();
 await expect(page.locator('article')).toContainText('已批准，当前材料已绑定');
 await page.screenshot({path:'../docs/stage4/evidence/page.png',fullPage:true});
 await page.getByRole('button',{name:'拒绝',exact:true}).click();
 await expect(page.locator('article h2')).toHaveText('cancelled');
 await page.getByRole('button',{name:'创建任务'}).click();
 await expect(page.locator('article h2')).toHaveText('queued');
 await page.getByRole('button',{name:'取消',exact:true}).click();
 await expect(page.locator('article h2')).toHaveText('cancelled');
});

test('interrupted task offers recovery and preserves completed boundary',async({page})=>{
 const seeded=await (await page.request.post('/__fixture/reset')).json();
 await page.goto('/');
 await page.locator('aside button').filter({hasText:seeded.interrupted.slice(0,8)}).click();
 await expect(page.locator('article')).toContainText('执行曾中断');
 await page.getByRole('button',{name:'恢复',exact:true}).click();
 await expect(page.locator('article h2')).toHaveText('queued');
 await expect(page.locator('article pre').first()).toContainText('planner');
});

test('narrow viewport stacks task list and detail',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 await page.goto('/');
 const columns=await page.locator('.layout').evaluate(el=>getComputedStyle(el).gridTemplateColumns);
 expect(columns.trim().split(/\s+/)).toHaveLength(1);
 await expect(page.getByRole('heading',{name:'从 Issue 到可审查的变更'})).toBeVisible();
});

test('recorded real artifacts expose full stress Diff and logs before approval',async({page})=>{
 const seeded=await (await page.request.post('/__fixture/recorded')).json();
 await page.goto('/');
 await page.locator('aside button').filter({hasText:seeded.recorded.slice(0,8)}).click();
 await expect(page.locator('article')).toContainText('470c13261a0a2474cda709645381a7779165083a');
 await expect(page.locator('article')).toContainText('"exit_code": 0');
 await expect(page.locator('article')).toContainText('"calls": 7');
 await expect(page.locator('article')).toContainText('[显示已截断]');
 await page.getByRole('button',{name:'展开完整产物（含完整 Diff 和测试日志）'}).click();
 await expect(page.locator('article')).toContainText('DIFF_END');
 await expect(page.locator('article')).toContainText('LOG_END');
 await page.getByRole('button',{name:'批准当前摘要'}).click();
 await expect(page.locator('article')).toContainText('已批准，当前材料已绑定');
});

test('publishing task exposes reconciliation after API interruption',async({page})=>{
 const seeded=await (await page.request.post('/__fixture/reset')).json();
 const response=await page.request.get(`/runs/${seeded.ready}`);
 const run={...await response.json(),status:'publishing',provider:'chat_completions'};
 const review=await (await page.request.get(`/runs/${seeded.ready}/review`)).json();
 let reconciliations=0;
 await page.route(`**/runs/${seeded.ready}`,route=>route.fulfill({json:run}));
 await page.route(`**/runs/${seeded.ready}/review`,route=>route.fulfill({json:{...review,approval:{approved:1}}}));
 await page.route(`**/runs/${seeded.ready}/publish`,async route=>{
  expect(route.request().postDataJSON()).toEqual({digest:review.digest,approved:true});
  reconciliations++;run.status='completed';await route.fulfill({json:{id:run.id}});
 });
 await page.goto('/');
 await page.locator('aside button').filter({hasText:seeded.ready.slice(0,8)}).click();
 await expect(page.locator('article h2')).toHaveText('publishing');
 const button=page.getByRole('button',{name:'发布 / 核对 Draft PR',exact:true});
 await expect(button).toBeEnabled();
 await button.click();
 await expect(page.locator('article h2')).toHaveText('completed');
 expect(reconciliations).toBe(1);
});
