from enum import StrEnum


class UserType(StrEnum):
    CUSTOMER = "customer"
    SALES = "sales"


class ApartmentType(StrEnum):
    APARTMENT = "Chung cư"
    SERVICED_APARTMENT_MINI = "Căn hộ dịch vụ, mini"
    DUPLEX = "Duplex"
    PENTHOUSE = "Penthouse"
    COLLECTIVE_APARTMENT_DORM = "Tập thể, cư xá"
    OFFICETEL = "Officetel"


class PropertyType(StrEnum):
    HOUSE = "Nhà ở"
    APARTMENT_CONDO = "Căn hộ/Chung cư"
    LAND = "Đất"
    OFFICE_COMMERCIAL_SPACE = "Văn phòng, Mặt bằng kinh doanh"


class CommercialType(StrEnum):
    SHOPHOUSE = "Shophouse"
    OFFICETEL = "Officetel"
    OFFICE = "Văn phòng"
    COMMERCIAL_SPACE = "Mặt bằng kinh doanh"


class PropertyDirection(StrEnum):
    EAST = "Hướng Đông"
    WEST = "Hướng Tây"
    SOUTH = "Hướng Nam"
    NORTH = "Hướng Bắc"
    NORTHEAST = "Hướng Đông Bắc"
    SOUTHEAST = "Hướng Đông Nam"
    NORTHWEST = "Hướng Tây Bắc"
    SOUTHWEST = "Hướng Tây Nam"


class FurnishingStatus(StrEnum):
    HIGH_END_FURNISHED = "Nội thất cao cấp"
    FULLY_FURNISHED = "Nội thất đầy đủ"
    BASIC_FINISH = "Hoàn thiện cơ bản"
    BARE_SHELL_HANDOVER = "Bàn giao thô"


class HouseType(StrEnum):
    STREET_FRONT_HOUSE = "Nhà mặt phố, mặt tiền"
    VILLA = "Nhà biệt thự"
    ALLEY_HOUSE = "Nhà ngõ, hẻm"
    TOWNHOUSE = "Nhà phố liền kề"


class LandType(StrEnum):
    RESIDENTIAL_LAND = "Đất thổ cư"
    PROJECT_LAND = "Đất nền dự án"
    INDUSTRIAL_LAND = "Đất công nghiệp"
    AGRICULTURAL_LAND = "Đất nông nghiệp"


class LegalInformation(StrEnum):
    CERTIFICATE_AVAILABLE = "Đã có sổ"
    CERTIFICATE_PENDING = "Đang chờ sổ"
    OTHER_DOCUMENTS = "Giấy tờ khác"
    NO_CERTIFICATE = "Không có sổ"
    SHARED_BOOK_NOTARIZED_MINUTE = "Sổ chung / công chứng vi bằng"
    HANDWRITTEN_DOCUMENTS = "Giấy tờ viết tay"
    DEPOSIT_CONTRACT = "Hợp đồng đặt cọc"
    SALE_PURCHASE_CONTRACT = "Hợp đồng mua bán"
    SEPARATE_PINK_BOOK = "Sổ hồng riêng"


class ListingType(StrEnum):
    RENT = "Cho thuê"
    SALE = "Mua bán"


class UserDemandType(StrEnum):
    BUY = "Mua"
    RENT = "Thuê"
    SELL = "Bán"
    LEASE = "Cho thuê"


APARTMENT_TYPE_VALUES = tuple(member.value for member in ApartmentType)
PROPERTY_TYPE_VALUES = tuple(member.value for member in PropertyType)
COMMERCIAL_TYPE_VALUES = tuple(member.value for member in CommercialType)
PROPERTY_DIRECTION_VALUES = tuple(member.value for member in PropertyDirection)
FURNISHING_STATUS_VALUES = tuple(member.value for member in FurnishingStatus)
HOUSE_TYPE_VALUES = tuple(member.value for member in HouseType)
LAND_TYPE_VALUES = tuple(member.value for member in LandType)
LEGAL_INFORMATION_VALUES = tuple(member.value for member in LegalInformation)
LISTING_TYPE_VALUES = tuple(member.value for member in ListingType)
LISTING_TYPE_VALUES_DB = LISTING_TYPE_VALUES
USER_DEMAND_TYPE_VALUES = tuple(member.value for member in UserDemandType)
