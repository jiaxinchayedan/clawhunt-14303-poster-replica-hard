/* 栎夏音乐节海报数据（虚构）。由 tools/gen_design.py 生成，请勿手改。
   票种读自 02-inputs/ticket_tiers.csv；图层标注与 02-inputs/海报标注.json 同源。 */
window.POSTER_DATA = {
  "artboard": {
    "width": 1200,
    "height": 720,
    "unit": "px",
    "scale": "1:1",
    "note": "设计稿用户单位 1:1 CSS px，不缩放，不写响应式"
  },
  "fontFamily": "\"Microsoft YaHei\", \"PingFang SC\", \"Noto Sans CJK SC\", sans-serif",
  "layers": [
    {
      "id": "bg",
      "name": "背景底色",
      "order": 1,
      "bbox": {
        "x": 0,
        "y": 0,
        "w": 1200,
        "h": 720
      },
      "fill": "#123B4A"
    },
    {
      "id": "slash",
      "name": "斜切色块",
      "order": 2,
      "bbox": {
        "x": 520,
        "y": 0,
        "w": 680,
        "h": 720
      },
      "fill": "#F2B441",
      "points": [
        [
          700,
          0
        ],
        [
          1200,
          0
        ],
        [
          1200,
          720
        ],
        [
          520,
          720
        ]
      ]
    },
    {
      "id": "title",
      "name": "主标题",
      "order": 3,
      "bbox": {
        "x": 72,
        "y": 132,
        "w": 560,
        "h": 208
      },
      "fontSize": 96,
      "color": "#FFF4DC"
    },
    {
      "id": "subtitle",
      "name": "副标题",
      "order": 4,
      "bbox": {
        "x": 72,
        "y": 364,
        "w": 560,
        "h": 48
      },
      "fontSize": 26,
      "color": "#F2B441"
    },
    {
      "id": "infobar",
      "name": "日期地点条",
      "order": 5,
      "bbox": {
        "x": 72,
        "y": 448,
        "w": 600,
        "h": 76
      },
      "fontSize": 22,
      "fill": "#E4572E",
      "color": "#FFF4DC"
    },
    {
      "id": "tiers",
      "name": "三行票种表",
      "order": 6,
      "bbox": {
        "x": 668,
        "y": 132,
        "w": 460,
        "h": 404
      },
      "fontSize": 22,
      "fill": "#0C2B37",
      "color": "#FFF4DC",
      "soldOutColor": "#8A9299"
    },
    {
      "id": "organizer",
      "name": "主办方条",
      "order": 7,
      "bbox": {
        "x": 0,
        "y": 648,
        "w": 1200,
        "h": 72
      },
      "fontSize": 20,
      "fill": "#0C2B37",
      "color": "#9CC3CF"
    }
  ],
  "texts": {
    "title": "栎夏音乐节",
    "subtitle": "两天两场 · 河滩现场 · 日落开唱",
    "organizerLeft": "主办：栎夏音乐节组委会（虚构）",
    "organizerRight": "本页票务数字为自拟演示数据"
  },
  "sessions": [
    {
      "id": "day1",
      "label": "首日场",
      "titleTag": "首日场 · DAY ONE",
      "dateVenue": "2027年7月17日 16:00 开场 · 栎夏河滩公园北岸草坪",
      "tiers": [
        {
          "tier": "早鸟票",
          "priceYuan": 280,
          "quota": 200,
          "sold": 200,
          "remaining": 0
        },
        {
          "tier": "预售票",
          "priceYuan": 380,
          "quota": 500,
          "sold": 431,
          "remaining": 69
        },
        {
          "tier": "现场票",
          "priceYuan": 480,
          "quota": 300,
          "sold": 187,
          "remaining": 113
        }
      ],
      "totalRemaining": 182
    },
    {
      "id": "day2",
      "label": "次日场",
      "titleTag": "次日场 · DAY TWO",
      "dateVenue": "2027年7月18日 15:30 开场 · 栎夏河滩公园南岸栈桥",
      "tiers": [
        {
          "tier": "早鸟票",
          "priceYuan": 280,
          "quota": 200,
          "sold": 164,
          "remaining": 36
        },
        {
          "tier": "预售票",
          "priceYuan": 380,
          "quota": 500,
          "sold": 500,
          "remaining": 0
        },
        {
          "tier": "现场票",
          "priceYuan": 480,
          "quota": 300,
          "sold": 96,
          "remaining": 204
        }
      ],
      "totalRemaining": 240
    }
  ]
};
