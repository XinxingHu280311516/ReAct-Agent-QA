import requests


def query_user(uid):
    response = requests.get(
        'https://uapis.cn/api/v1/social/bilibili/userinfo',
        params={'uid': uid},
    ).json()

    if 'code' in response:
        return f"查询失败：{response.get('message')}"

    name = response.get('name', '未知')
    sex = response.get('sex', '保密')
    level = response.get('level', '未知')
    return f'昵称:{name}   性别:{sex}   B站等级:{level}'


if __name__ == '__main__':
    print(query_user(2068060387))