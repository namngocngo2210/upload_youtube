"""Script to create sample Excel file for upload"""
import pandas as pd

df = pd.DataFrame({
    'title': [
        'Video Demo 1 - Gaming Tutorial',
        'Video Demo 2 - Daily Vlog', 
        'Video Demo 3 - Music Cover'
    ],
    'description': [
        'Hướng dẫn chơi game chi tiết cho người mới bắt đầu.\n\nĐừng quên Like và Subscribe!',
        'Một ngày của mình - Vlog hàng ngày.\n\n#vlog #daily #lifestyle',
        'Cover bài hát acoustic.\n\nOriginal: Artist Name\nCover by: Channel Name'
    ],
    'file_path': [
        'video1.mp4',  # Chỉ cần tên file, không cần full path
        'video2.mp4',
        'video3.mp4'
    ],
    'publish_at': [
        '15-12-2025 17:00',
        '15-12-2025 18:00',
        '16-12-2025 10:00'
    ],
    'tags': [
        'gaming, tutorial, tips, beginner, guide',
        'vlog, daily, lifestyle, vietnam',
        'music, cover, acoustic, guitar'
    ]
})

df.to_excel('sample_upload.xlsx', index=False)
print('Created: sample_upload.xlsx')
print('\nLưu ý: Chọn thư mục chứa video trong app trước khi load file Excel này!')
