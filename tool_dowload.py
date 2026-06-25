var getid=async function(sec_user_id,max_cursor){
var res=await fetch("https://www.douyin.com/aweme/v1/web/aweme/post/?device_platform=webapp&aid=6383&channel=channel_pc_web&sec_user_id="+sec_user_id+"&max_cursor="+max_cursor, {
  "headers": {
    "accept": "application/json, text/plain, */*",
    "accept-language": "vi",
    "sec-ch-ua": "\"Not?A_Brand\";v=\"8\", \"Chromium\";v=\"108\", \"Microsoft Edge\";v=\"108\"",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "\"Windows\"",
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin"
  },
  "referrer": "https://www.douyin.com/user/MS4wLjABAAAAl1WAod3vy6OAPHxyJPOJBwbHMBHluRC3okW8QkwoY5g",
  "referrerPolicy": "strict-origin-when-cross-origin",
  "body": null,
  "method": "GET",
  "mode": "cors",
  "credentials": "include"
});
try{
    res=await res.json();
}catch(e){
    res=await getid(sec_user_id,max_cursor);
    console.log(e);
}
return res;
}

var translateText=async function(text){
try{
    var url = "https://translate.googleapis.com/translate_a/single?client=gtx&sl=zh-CN&tl=vi&dt=t&q=" + encodeURIComponent(text);
    var response = await fetch(url);
    var data = await response.json();
    if(data && data[0] && data[0][0] && data[0][0][0]){
        return data[0].map(item => item[0]).join('');
    }
    return text;
}catch(e){
    console.log("❌ Lỗi khi dịch:", e);
    return text;
}
}

var download=async function(url, aweme_id, desc, date, index){
var translatedDesc = await translateText(desc);
var cleanTitle = translatedDesc.replace(/[\\/:*?"<>|]/g, '').trim();
var file_name = date + "_" + String(index).padStart(3, '0') + "_" + cleanTitle + ".mp4";
console.log(`   📝 Gốc: ${desc}`);
console.log(`   ✅ Dịch: ${translatedDesc}`);
var data=await fetch(url, {
  "headers": {
    "accept": "*/*",
    "accept-language": "vi,en-US;q=0.9,en;q=0.8",
    "range": "bytes=0-",
    "sec-ch-ua": "\"Not?A_Brand\";v=\"8\", \"Chromium\";v=\"108\", \"Microsoft Edge\";v=\"108\"",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "\"Windows\"",
    "sec-fetch-dest": "video",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "cross-site"
  },
  "referrer": "https://www.douyin.com/",
  "referrerPolicy": "strict-origin-when-cross-origin",
  "body": null,
  "method": "GET",
  "mode": "cors",
  "credentials": "omit"
});
data=await data.blob();
var a = document.createElement("a");
a.href = window.URL.createObjectURL(data);
a.download = file_name;
a.click();
}

var waitforme=function(millisec) {
return new Promise(resolve => {
    setTimeout(() => { resolve('') }, millisec);
})
}

var run=async function(){
var result=[];
var hasMore=1;
var sec_user_id=location.pathname.replace("/user/","");
var max_cursor=0;
if(!confirm("Tải toàn bộ video của kênh này?\n\n⚠️ CẢNH BÁO: Có thể rất nhiều video!\nThời gian tải sẽ lâu!\n\n✨ Tính năng: Tự động dịch title từ Tiếng Trung sang Tiếng Việt")){
    return;
}
console.log("🔄 Bắt đầu lấy danh sách video...");
while(hasMore==1){
    try {
        var moredata=await getid(sec_user_id,max_cursor);
        hasMore=moredata['has_more'];
        max_cursor=moredata['max_cursor'];
        for(var i in moredata['aweme_list']){
            var video = moredata['aweme_list'][i];
            var videoUrl = video['video']['play_addr']['url_list'][0];
            var createTime = video['create_time'] * 1000;
            var date = new Date(createTime);
            var dateStr = date.getFullYear() + String(date.getMonth() + 1).padStart(2, '0') + String(date.getDate()).padStart(2, '0');
            if(!videoUrl.startsWith("https")) {
                videoUrl = videoUrl.replace("http", "https");
            }
            result.push([videoUrl, video['aweme_id'], video['desc'], dateStr]);
        }
        console.clear();
        console.log("📊 Tổng Videos tìm thấy: " + result.length);
        console.log("⏳ Đang lấy thêm... (has_more: " + hasMore + ")");
    } catch(e) {
        console.log("❌ Lỗi khi lấy dữ liệu: ", e);
        break;
    }
}
console.clear();
console.log("✅ Đã lấy xong danh sách: " + result.length + " video");
console.log("🌐 Đang dịch và tải video...");
for(var i=0; i<result.length; i++){
    try {
        await waitforme(2000);
        console.log(`⬇️ Đang xử lý ${i+1}/${result.length}:`);
        await download(result[i][0], result[i][1], result[i][2], result[i][3], i+1);
    } catch(e) {
        console.log(`❌ Lỗi tải video ${i+1}: ${e.message}`);
    }
}
console.log("🎉 Hoàn thành tải " + result.length + " video!");
alert("Tải xong " + result.length + " video!\nĐã tự động dịch title sang Tiếng Việt");
}
run();
#############################SẮP xếp giảm giần
async function getIdPage(sec_user_id, max_cursor) {
const url = `https://www.douyin.com/aweme/v1/web/aweme/post/?device_platform=webapp&aid=6383&channel=channel_pc_web&sec_user_id=${sec_user_id}&max_cursor=${max_cursor}`;
try {
    const res = await fetch(url, { method: "GET", credentials: "include" });
    return await res.json();
} catch (e) {
    await new Promise(r => setTimeout(r, 800));
    return getIdPage(sec_user_id, max_cursor);
}
}

function safeText(text) {
if (!text) return "";
return text.replace(/\r?\n|\r/g, " ").replace(/\s+/g, " ").trim();
}

(async function(){
const sec_user_id = location.pathname.replace("/user/", "");
if(!sec_user_id){ alert("Không lấy được sec_user_id từ URL!"); return; }

let max_cursor = 0, hasMore = 1;
let globalIndex = 1;
let videoInfoExport = [];

// Thu thập toàn bộ video
while(hasMore == 1) {
    const page = await getIdPage(sec_user_id, max_cursor);
    if(!page || !page.aweme_list || page.aweme_list.length === 0) break;

    hasMore = page.has_more;
    max_cursor = page.max_cursor;

    for(let i = 0; i < page.aweme_list.length; i++){
        const item = page.aweme_list[i];

        const stats = item.statistics || {};
        const diggCount = stats.digg_count || 0;
        const shareCount = stats.share_count || 0;

        videoInfoExport.push({
            position: globalIndex, // giữ nguyên vị trí gốc
            aweme_id: item.aweme_id,
            desc: safeText(item.desc),
            digg_count: diggCount,
            share_count: shareCount
        });

        console.log(`Thu thập video #${globalIndex}: ${item.aweme_id}`);
        globalIndex++;
    }

    await new Promise(r => setTimeout(r, 500)); // tránh rate-limit
}

// Sắp xếp giảm dần theo Like nhưng giữ vị trí gốc
videoInfoExport.sort((a, b) => b.digg_count - a.digg_count);

// Xuất TXT UTF-8
if(videoInfoExport.length > 0){
    let txtContent = "Vị trí | aweme_id | Description | Likes | Shares\n\n";
    videoInfoExport.forEach(v => {
        txtContent += `${v.position} | ${v.aweme_id} | ${v.desc} | ${v.digg_count} | ${v.share_count}\n`;
    });

    const blob = new Blob([txtContent], { type: "text/plain;charset=utf-8" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `douyin_channel_${sec_user_id}_info_sorted_like.txt`;
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),5000);
}

alert(`Đã xuất thông tin ${videoInfoExport.length} video toàn bộ kênh theo Like giảm dần nhưng giữ vị trí gốc.`);
})();
##################################tải theo stt
var
getid =async function(sec_user_id, max_cursor)
{
    var
res = await fetch(
    "https://www.douyin.com/aweme/v1/web/aweme/post/?device_platform=webapp&aid=6383&channel=channel_pc_web&sec_user_id=" + sec_user_id + "&max_cursor=" + max_cursor,
    {
        "headers": {
            "accept": "application/json, text/plain, */*",
            "accept-language": "vi",
            "sec-ch-ua": "\"Not?A_Brand\";v=\"8\", \"Chromium\";v=\"108\", \"Microsoft Edge\";v=\"108\"",
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "\"Windows\"",
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-origin"
        },
        "referrer": "https://www.douyin.com/user/MS4wLjABAAAAl1WAod3vy6OAPHxyJPOJBwbHMBHluRC3okW8QkwoY5g",
        "referrerPolicy": "strict-origin-when-cross-origin",
        "body": null,
        "method": "GET",
        "mode": "cors",
        "credentials": "include"
    });
try{
res=await res.json();
}catch(e){
res=await getid(sec_user_id, max_cursor);
console.log(e);
}
return res;
}

var
download =async function(url, aweme_id, desc, date, index)
{
var
cleanTitle = desc.replace( / [ ^\w\s -] / gi, '').replace( / [\s_ -]+ / g, '_').substring(0, 50).trim();
var
file_name = date + "_" + String(index).padStart(3, '0') + "_" + cleanTitle + ".mp4";

var
data = await fetch(url, {
    "headers": {
        "accept": "*/*",
        "accept-language": "vi,en-US;q=0.9,en;q=0.8",
        "range": "bytes=0-",
        "sec-ch-ua": "\"Not?A_Brand\";v=\"8\", \"Chromium\";v=\"108\", \"Microsoft Edge\";v=\"108\"",
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": "\"Windows\"",
        "sec-fetch-dest": "video",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "cross-site"
    },
    "referrer": "https://www.douyin.com/",
    "referrerPolicy": "strict-origin-when-cross-origin",
    "body": null,
    "method": "GET",
    "mode": "cors",
    "credentials": "omit"
});
data = await data.blob();
var
a = document.createElement("a");
a.href = window.URL.createObjectURL(data);
a.download = file_name;
a.click();
console.log(`✅ Đã
tải: ${file_name}
`);
}

var
waitforme = function(millisec)
{
return new
Promise(resolve= > {
    setTimeout(() = > {resolve('')}, millisec);
})
}

var
createDownloaderUI = function()
{
var
ui = document.createElement('div');
ui.id = 'douyinDownloader';
ui.style.cssText = `
position: fixed;
top: 20
px;
right: 20
px;
z - index: 999999;
background: linear - gradient(135
deg,  # 667eea 0%, #764ba2 100%);
color: white;
padding: 25
px;
border - radius: 15
px;
min - width: 320
px;
box - shadow: 0
10
px
30
px
rgba(0, 0, 0, 0.4);
font - family: Arial, sans - serif;
backdrop - filter: blur(10
px);
border: 2
px
solid
rgba(255, 255, 255, 0.2);
`;

ui.innerHTML = `
               < div
style = "display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px;" >
        < h3
style = "margin: 0; font-size: 18px;" >📥 Douyin
Downloader < / h3 >
               < button
id = "closeBtn"
style = "
background: rgba(255, 255, 255, 0.2);
color: white;
border: none;
width: 30
px;
height: 30
px;
border - radius: 50 %;
cursor: pointer;
font - size: 16
px;
display: flex;
align - items: center;
justify - content: center;
transition: all
0.3
s;
">✕</button>
< / div >

    < div
style = "background: rgba(0,0,0,0.3); padding: 12px; border-radius: 8px; margin-bottom: 15px; font-size: 12px;" >
        < strong >📝 HƯỚNG
DẪN
NHẬP: < / strong > < br >
• < code > 1 < / code > - Tải
video
số
1 < br >
• < code > 3 - 5 < / code > - Tải
video
3, 4, 5 < br >
• < code > 1, 10, 15 - 20 < / code > - Tải
1, 10
và
15
đến
20 < br >
• < code > Enter < / code > để
tải
nhanh
< / div >

    < input
type = "text"
id = "videoNumbers"
placeholder = "VD: 1, 3-5, 10-20"
style = "width: 100%; padding: 12px; border: none; border-radius: 8px; margin-bottom: 15px;
font - size: 14
px;
box - sizing: border - box;
background: rgba(255, 255, 255, 0.9);
color:  # 000;">
< button
id = "downloadBtn"
style = "
width: 100 %;
padding: 12
px;
background:  # ff6b6b; color: white;
border: none;
border - radius: 8
px;
font - size: 16
px;
font - weight: bold;
cursor: pointer;
transition: all
0.3
s;
">🚀 TẢI VIDEO</button>
< div
id = "status"
style = "margin-top: 15px; font-size: 12px; text-align: center;" > < / div >
                                                                       < div
id = "progress"
style = "margin-top: 10px; font-size: 14px; font-weight: bold;" > < / div >
                                                                      `;

document.body.appendChild(ui);

// Nút
đóng
document.getElementById('closeBtn').onclick = function()
{
    document.getElementById('douyinDownloader').remove();
console.log('❌ Đã đóng Douyin Downloader');
};

return ui;
}

var
parseVideoNumbers = function(input)
{
var
numbers = [];
var
parts = input.split(',');

for (var part of parts) {
    part = part.trim();
if (part.includes('-')) {
var range = part.split('-').map(n = > parseInt(n.trim()));
for (var i = range[0]; i <= range[1]; i++) {
numbers.push(i);
}
} else {
var num = parseInt(part);
if (!isNaN(num)) numbers.push(num);
}
}

return numbers.filter((item, index, self) = > self.indexOf(item) == = index).sort((a, b) = > a - b);
}

var
isDownloading = false;
var
max_cursor = 0;

var
runSingleDownload = async function()
{
if (isDownloading) {
alert('⏳ Đang tải, vui lòng đợi!');
return;
}

var
sec_user_id = location.pathname.replace("/user/", "");
var
result = [];
var
hasMore = 1;
var
targetNumbers = parseVideoNumbers(document.getElementById('videoNumbers').value);
var
statusEl = document.getElementById('status');
var
progressEl = document.getElementById('progress');
var
downloadBtn = document.getElementById('downloadBtn');

if (targetNumbers.length === 0)
{
statusEl.innerHTML = '❌ Vui lòng nhập số hợp lệ!<br><small>VD: 1, 3-5, 10-20</small>';
return;
}

isDownloading = true;
downloadBtn.disabled = true;
downloadBtn.innerHTML = '⏳ ĐANG LẤY DANH SÁCH...';
statusEl.innerHTML = `📊 Chuẩn
bị
tải ${targetNumbers.length}
video...
`;

// Lấy
toàn
bộ
danh
sách
video
while (hasMore == 1) {
try {
var moredata = await getid(sec_user_id, max_cursor);
hasMore = moredata['has_more'];
max_cursor = moredata['max_cursor'];

for (var i in moredata['aweme_list']) {
var video = moredata['aweme_list'][i];
var videoUrl = video['video']['play_addr']['url_list'][0];

var createTime = video['create_time'] * 1000;
var date = new Date(createTime);
var dateStr = date.getFullYear() +
String(date.getMonth() + 1).padStart(2, '0') +
String(date.getDate()).padStart(2, '0');

if (!videoUrl.startsWith("https")) {
videoUrl = videoUrl.replace("http", "https");
}

result.push([videoUrl, video['aweme_id'], video['desc'], dateStr]);
}
} catch(e) {
console.log("❌ Lỗi:", e);
break;
}
}

var
totalVideos = result.length;
var
foundVideos = [];

// Tìm
các
video
theo
số
thứ
tự
for (var num of targetNumbers) {
if (num <= totalVideos & & num > 0) {
foundVideos.push(result[num - 1]);
}
}

if (foundVideos.length === 0) {
statusEl.innerHTML = `❌ Không tìm thấy video nào! < br > < small > Kênh chỉ có ${totalVideos} video < / small > `;
isDownloading = false;
downloadBtn.disabled = false;
downloadBtn.innerHTML = '🚀 TẢI VIDEO';
return;
}

statusEl.innerHTML = `✅ Tìm
thấy ${foundVideos.length} /${targetNumbers.length}
video.Bắt
đầu
tải...
`;

// Tải
từng
video
for (var i = 0; i < foundVideos.length; i++) {
    try {
    await waitforme(1500);
    var videoInfo = foundVideos[i];
    progressEl.innerHTML = `⬇️ ${i+1} / ${foundVideos.length}: $
        {videoInfo[3]}
    _${String(targetNumbers[i]).padStart(3, '0')}
    _${videoInfo[1]}
    `;
    await download(videoInfo[0], videoInfo[1], videoInfo[2], videoInfo[3], targetNumbers[i]);
    } catch(e)
    {
        console.log(`❌ Lỗi
    tải
    video ${i + 1}: `, e);
    }
    }

    statusEl.innerHTML = `🎉 Hoàn
    thành
    tải ${foundVideos.length}
    video!`;
    progressEl.innerHTML = '';
    isDownloading = false;
    downloadBtn.disabled = false;
    downloadBtn.innerHTML = '🚀 TẢI VIDEO';
    }

    var
    initDownloader = function()
    {
    if (document.getElementById('douyinDownloader'))
    return;

    var
    ui = createDownloaderUI();

    document.getElementById('downloadBtn').onclick = runSingleDownload;

    document.getElementById('videoNumbers').addEventListener('keypress', function(e)
    {
    if (e.key === 'Enter')
    {
        runSingleDownload();
    }
    });

    console.log('🎯 Douyin Single Video Downloader đã sẵn sàng!');
    };

    initDownloader();
    https: // hosyquan.com / tool - prompt /